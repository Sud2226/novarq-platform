"""AI provider abstraction.

- AnthropicProvider calls the Claude API (server-side key only, from ANTHROPIC_API_KEY).
- MockProvider is a deterministic, rule-based copilot used when no key is configured, in tests and
  in demos. It goes through exactly the same tool gateway, approvals and audit trail.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

from ..config import get_settings

if TYPE_CHECKING:
    from .orchestrator import Gateway


class ProviderError(Exception):
    pass


class AnthropicProvider:
    name = "anthropic"

    def __init__(self) -> None:
        import anthropic

        s = get_settings()
        self._anthropic = anthropic
        self.client = anthropic.Anthropic(api_key=s.anthropic_api_key, max_retries=2, timeout=120)
        self.model = s.ai_model
        self.effort = s.ai_effort

    def run(self, *, system, context_note, history, message, gateway: "Gateway", max_steps: int):
        from .orchestrator import tool_result_json

        A = self._anthropic
        messages: list = [{"role": t["role"], "content": t["content"]} for t in history if t.get("content")]
        # Keep alternation valid: history must start with a user turn.
        while messages and messages[0]["role"] != "user":
            messages.pop(0)
        messages.append({"role": "user", "content": f"<context>{context_note}</context>\n\n{message}"})
        tools = gateway.tool_schemas(strict=True)
        usage = {"input_tokens": 0, "output_tokens": 0}
        text_out = ""
        for _ in range(max_steps):
            try:
                resp = self.client.beta.messages.create(
                    model=self.model,
                    max_tokens=16000,
                    system=system,
                    tools=tools,
                    messages=messages,
                    thinking={"type": "adaptive"},
                    output_config={"effort": self.effort},
                    betas=["server-side-fallback-2026-07-01"],
                    fallbacks="default",
                )
            except A.AuthenticationError:
                raise ProviderError("the server's AI API key was rejected")
            except A.RateLimitError:
                raise ProviderError("rate limited by the AI provider, try again shortly")
            except A.BadRequestError as e:
                raise ProviderError(f"request rejected ({getattr(e, 'message', e)})")
            except A.APIStatusError as e:
                raise ProviderError(f"provider error {e.status_code}")
            except A.APIConnectionError:
                raise ProviderError("could not reach the AI provider")
            usage["input_tokens"] += resp.usage.input_tokens or 0
            usage["output_tokens"] += resp.usage.output_tokens or 0
            text_out = "".join(b.text for b in resp.content if b.type == "text").strip()
            if resp.stop_reason == "refusal":
                return (text_out or "I can't help with that request."), usage
            if resp.stop_reason == "pause_turn":
                messages.append({"role": "assistant", "content": resp.content})
                continue
            tool_uses = [b for b in resp.content if b.type == "tool_use"]
            if resp.stop_reason != "tool_use" or not tool_uses:
                return text_out or "(no answer)", usage
            messages.append({"role": "assistant", "content": resp.content})
            results = []
            for tu in tool_uses:
                r = gateway.call(tu.name, tu.input if isinstance(tu.input, dict) else {})
                results.append({"type": "tool_result", "tool_use_id": tu.id, "content": tool_result_json(r.content), "is_error": not r.ok})
            messages.append({"role": "user", "content": results})
        return (text_out + "\n\n(Stopped after the maximum number of tool steps.)").strip(), usage


# ---------------------------------------------------------------- mock
def _d(iso: str | None, default: str = "not scheduled") -> str:
    if not iso:
        return default
    try:
        return datetime.fromisoformat(iso).strftime("%d %b %Y, %H:%M UTC")
    except ValueError:
        return iso


def _fmt_money(v) -> str:
    return f"{float(v or 0):,.0f}"


class MockProvider:
    """Keyword-routed planner. Not intelligent, but honest: every fact it states comes from a tool call."""

    name = "mock"
    model = "leadpilot-mock-1"

    def run(self, *, system, context_note, history, message, gateway: "Gateway", max_steps: int):
        m = message.lower()
        lead_match = re.search(r"lead id ([0-9a-f-]{36})", context_note)
        lead_id = lead_match.group(1) if lead_match else None
        if not lead_id:
            ids = re.findall(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", m)
            lead_id = ids[0] if ids else None
        zero = {"input_tokens": 0, "output_tokens": 0}
        allowed = gateway.allowed
        wants_create = any(w in m for w in ("create", "schedule", "add task", "remind", "set up"))

        if lead_id and any(w in m for w in ("quote", "quotation")) and "create_quote_draft" in allowed:
            return self._quote(gateway, lead_id), zero
        if lead_id and any(w in m for w in ("draft", "email", "proposal", "message")) and ("create_email_draft" in allowed):
            return self._email(gateway, lead_id, proposal="proposal" in m), zero
        if lead_id and "priority" in m and "update_lead_priority" in allowed and not any(w in m for w in ("summar", "review")):
            return self._priority(gateway, lead_id), zero
        if lead_id and any(w in m for w in ("next", "suggest", "recommend", "summar", "review", "missing", "tell me")):
            return self._lead_summary(gateway, lead_id, propose="create_followup_task" in allowed and (wants_create or "follow" in m or "review" in m)), zero
        if any(w in m for w in ("follow", "attention", "overdue", "need")):
            return self._followups(gateway, propose=wants_create and "create_followup_task" in allowed), zero
        if any(w in m for w in ("not been contacted", "not contacted", "recently", "stagnant", "stale", "stuck")):
            return self._stale(gateway), zero
        if "today" in m or "activities" in m or "tasks" in m:
            return self._today(gateway), zero
        if any(w in m for w in ("pipeline", "summar", "performance", "forecast", "how are we", "conversion")):
            return self._pipeline(gateway), zero
        if lead_id:
            return self._lead_summary(gateway, lead_id, propose=False), zero
        return self._pipeline(gateway, intro=(
            "I'm running in offline demo mode (no AI key configured), so I answer from fixed playbooks. "
            "Try: “Which leads need follow-up?”, “Summarise my sales pipeline”, “Which opportunities have not been contacted recently?”, "
            "or open a lead and ask me to summarise it or draft a proposal.\n\n")), zero

    # -- playbooks
    def _pipeline(self, gw, intro=""):
        r = gw.call("get_pipeline", {})
        if not r.ok:
            return r.content["error"]
        k = r.content["kpis"]
        lines = [f"- {s['stage'].title()}: {s['count']} ({_fmt_money(s['value'])})" for s in r.content["stages"] if s["count"]]
        stag = r.content["stagnant_opportunities"]
        out = (f"{intro}**Pipeline summary**\n"
               f"- {k['open_opportunities']} open opportunities worth {_fmt_money(k['pipeline_value'])}\n"
               f"- Won {k['won_opportunities']} / lost {k['lost_opportunities']} (win rate {k['conversion_rate']}%)\n"
               f"- {k['total_leads']} leads, {k['new_leads_this_month']} new this month, {k['qualified_leads']} qualified\n"
               f"- {k['follow_ups_due']} follow-ups due, {k['overdue_activities']} overdue activities\n")
        if lines:
            out += "\n**By stage**\n" + "\n".join(lines) + "\n"
        if stag:
            out += "\n**Stagnant (no stage change in 14+ days)**\n" + "\n".join(f"- {o['name']} in {o['stage']} for {o['days_in_stage']} days ({_fmt_money(o['amount'])})" for o in stag[:5])
        return out.strip()

    def _followups(self, gw, propose: bool):
        overdue = gw.call("get_leads", {"follow_up": "overdue", "limit": 10})
        none = gw.call("get_leads", {"follow_up": "none", "limit": 10})
        if not overdue.ok:
            return overdue.content["error"]
        o, n = overdue.content["leads"], (none.content["leads"] if none.ok else [])
        if not o and not n:
            return "No leads need attention right now: every open lead has a follow-up scheduled in the future."
        out = ""
        if o:
            out += "**Overdue follow-ups**\n" + "\n".join(f"- {l['title']} ({l['contact'] or 'no contact'}), due {_d(l['next_follow_up_at'])[:11]}, {l['priority']} priority" for l in o) + "\n\n"
        if n:
            out += "**Open leads with no follow-up scheduled**\n" + "\n".join(f"- {l['title']} ({l['status']}, score {l['score']})" for l in n) + "\n\n"
        if propose:
            due = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=5, minute=0, second=0, microsecond=0)
            made = 0
            for l in (o + n)[:5]:
                r = gw.call("create_followup_task", {"lead_id": l["id"], "activity_type": "call", "description": f"Follow up with {l['contact'] or 'the customer'} about {l['title']}", "due_at": due.isoformat()})
                made += 1 if r.ok else 0
            out += f"I've proposed {made} follow-up task(s) for tomorrow. They are waiting for your approval below."
        else:
            out += "Ask me to “create follow-up tasks” and I'll propose them for your approval."
        return out.strip()

    def _stale(self, gw):
        r = gw.call("get_leads", {"not_contacted_days": 7, "limit": 15})
        if not r.ok:
            return r.content["error"]
        p = gw.call("get_pipeline", {})
        leads = r.content["leads"]
        out = ("**Open leads not contacted in 7+ days**\n" + "\n".join(f"- {l['title']}: last contact {_d(l['last_contacted_at'], 'never')[:11]}, {_fmt_money(l['estimated_value'])}" for l in leads)) if leads else "Every open lead has been contacted in the last 7 days."
        if p.ok and p.content["stagnant_opportunities"]:
            out += "\n\n**Opportunities stuck in a stage 14+ days**\n" + "\n".join(f"- {o['name']} ({o['stage']}, {o['days_in_stage']} days)" for o in p.content["stagnant_opportunities"][:8])
        return out

    def _today(self, gw):
        today = gw.call("get_activities", {"view": "today", "limit": 20})
        done = gw.call("get_activities", {"view": "completed", "limit": 20})
        if not today.ok:
            return today.content["error"]
        t, d = today.content["activities"], (done.content["activities"] if done.ok else [])
        out = f"**Today**: {len(t)} open task(s) due, {len(d)} completed so far.\n"
        if t:
            out += "\n" + "\n".join(f"- {'⚠️ ' if a['overdue'] else ''}{a['type']}: {a['description_untrusted'][:80]}{' — ' + a['lead_title'] if a['lead_title'] else ''}" for a in t)
        return out

    def _lead_summary(self, gw, lead_id, propose: bool):
        r = gw.call("summarise_lead", {"lead_id": lead_id})
        if not r.ok:
            return r.content["error"]
        c = r.content
        l = c["lead"]
        out = (f"**{l['title']}** — {l['status']}, {l['priority']} priority, score {l['score']}/100\n"
               f"- Contact: {l['contact'] or 'unknown'}{' at ' + l['company'] if l['company'] else ''}\n"
               f"- Value: {_fmt_money(l['estimated_value'])}; source: {l['source'] or 'unknown'}\n"
               f"- Next follow-up: {_d(l['next_follow_up_at'])}; last contact: {_d(l['last_contacted_at'], 'never')[:11]}\n")
        if c["requirement_untrusted"]:
            out += f"- Requirement: {c['requirement_untrusted'][:300]}\n"
        if c["opportunities"]:
            out += "- Opportunities: " + "; ".join(f"{o['name']} ({o['stage']}, {_fmt_money(o['amount'])})" for o in c["opportunities"]) + "\n"
        if c["missing_fields"]:
            out += f"\n**Missing information**: {', '.join(c['missing_fields'])}\n"
        nxt = self._next_action(l, c)
        out += f"\n**Suggested next action**: {nxt[1]}"
        if propose:
            r2 = gw.call("create_followup_task", {"lead_id": lead_id, "activity_type": nxt[0], "description": nxt[1], "due_at": nxt[2].isoformat()})
            if r2.ok:
                out += "\n\nI've proposed this as a follow-up task. Approve it below to add it."
        return out

    @staticmethod
    def _next_action(l, c):
        tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=5, minute=0, second=0, microsecond=0)
        st = l["status"]
        if st == "new":
            return "call", "Make first contact by phone and qualify budget, timeline and decision maker.", tomorrow
        if "email" in c["missing_fields"] or "phone" in c["missing_fields"]:
            return "task", "Collect missing contact details (email/phone) before the next touchpoint.", tomorrow
        if st == "contacted":
            return "meeting", "Book a discovery meeting to confirm requirements and budget.", tomorrow
        if st == "qualified":
            return "email", "Send a tailored proposal based on the confirmed requirement.", tomorrow
        if st in ("proposal", "negotiation"):
            return "call", "Call to walk through the proposal and handle objections; agree a decision date.", tomorrow
        return "task", "Review the account and plan the next step.", tomorrow

    def _email(self, gw, lead_id, proposal: bool):
        r = gw.call("summarise_lead", {"lead_id": lead_id})
        if not r.ok:
            return r.content["error"]
        l, c = r.content["lead"], r.content
        first = (l["contact"] or "there").split()[0]
        need = (c["requirement_untrusted"] or l["title"]).strip().rstrip(".")
        if proposal:
            subject = f"Proposal: {l['title']}"
            body = (f"Hi {first},\n\nThank you for your time discussing {l['title'].lower()}. Based on what you shared, here is how we propose to help:\n\n"
                    f"1. Understanding your goals: {need[:300]}.\n2. Our approach: a short discovery phase, followed by delivery in clear milestones with weekly updates.\n"
                    f"3. Next steps: a 30-minute call to confirm scope, after which we will share a detailed quotation.\n\n"
                    f"Would any time this week work for a quick call?\n\nBest regards,\n{gw.ctx.user.full_name}")
        else:
            subject = f"Following up: {l['title']}"
            body = (f"Hi {first},\n\nI wanted to follow up on your enquiry about {l['title'].lower()}. "
                    f"Do you have a few minutes this week to talk through your requirements and timeline?\n\nBest regards,\n{gw.ctx.user.full_name}")
        r2 = gw.call("create_email_draft", {"lead_id": lead_id, "subject": subject, "body": body})
        if not r2.ok:
            return r2.content["error"]
        return f"I've drafted a {'proposal' if proposal else 'follow-up'} email for **{l['title']}**. It's waiting for your approval below; approving saves it as a draft (nothing is sent).\n\n**Subject:** {subject}\n\n{body}"

    def _quote(self, gw, lead_id):
        r = gw.call("summarise_lead", {"lead_id": lead_id})
        if not r.ok:
            return r.content["error"]
        l = r.content["lead"]
        value = l["estimated_value"] or 0
        if not value:
            return f"**{l['title']}** has no estimated value, so I won't invent prices. Add an estimated value or tell me the line items and amounts."
        items = [{"description": "Discovery and planning", "quantity": 1, "unit_price": round(value * 0.2, 2)},
                 {"description": "Delivery", "quantity": 1, "unit_price": round(value * 0.7, 2)},
                 {"description": "Support (first month)", "quantity": 1, "unit_price": round(value * 0.1, 2)}]
        r2 = gw.call("create_quote_draft", {"lead_id": lead_id, "subject": f"Quotation: {l['title']}", "body": f"Quotation for {l['title']}, based on the estimated value on file. Please review before sharing.", "line_items": items})
        if not r2.ok:
            return r2.content["error"]
        return f"I've prepared a quotation draft for **{l['title']}** that splits the estimated value of {_fmt_money(value)} into three phases. Review and approve it below to save it."

    def _priority(self, gw, lead_id):
        r = gw.call("summarise_lead", {"lead_id": lead_id})
        if not r.ok:
            return r.content["error"]
        l = r.content["lead"]
        score = l["score"]
        p = "high" if score >= 60 else "medium" if score >= 30 else "low"
        if p == l["priority"]:
            return f"**{l['title']}** is already {p} priority, which matches its score of {score}/100."
        gw.call("update_lead_priority", {"lead_id": lead_id, "priority": p, "reason": f"Lead score is {score}/100"})
        return f"Based on a score of {score}/100 I suggest changing **{l['title']}** from {l['priority']} to {p} priority. Approve below to apply it."


def get_provider():
    s = get_settings()
    if s.resolved_ai_provider == "anthropic":
        if not s.anthropic_api_key:
            raise ProviderError("ANTHROPIC_API_KEY is not set on the server")
        return AnthropicProvider()
    return MockProvider()
