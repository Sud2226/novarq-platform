import { Stack, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { Linking, ScrollView, Text, View } from "react-native";
import { ApprovalCard } from "../../components/Approval";
import { Markdown } from "../../components/Markdown";
import { Button, ErrorText, Field, Hint, Pill, PriorityPill, StagePill, WhenChips, s } from "../../components/ui";
import { useOnboarding } from "../../lib/onboarding";
import { api } from "../../lib/api";
import { cap, money, overdue, when } from "../../lib/format";
import { C } from "../../lib/theme";
import { ACTIVITY_TYPES, STAGES, type Activity, type ActivityType, type ChatResponse, type Lead, type Opportunity } from "../../lib/types";
import { useApi } from "../../lib/useApi";

export default function LeadDetail() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const lead = useApi<Lead>(`/leads/${id}`);
  const acts = useApi<Activity[]>(`/leads/${id}/activities`);
  const opps = useApi<Opportunity[]>(`/opportunities?lead_id=${id}`);
  const { refresh } = useOnboarding();
  const [remind, setRemind] = useState<{ label: string; at: Date } | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [type, setType] = useState<ActivityType>("call");
  const [note, setNote] = useState("");
  const [ai, setAi] = useState<ChatResponse | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const l = lead.data;
  const c = l?.contact;
  const digits = c?.phone?.replace(/\D/g, "");

  const log = async () => {
    setBusy("log"); setErr(null);
    try {
      await api("/activities", { body: { lead_id: id, activity_type: type, description: note, completed: !remind && type !== "task", due_at: remind?.at.toISOString() ?? null } });
      if (remind) await api(`/leads/${id}`, { method: "PATCH", body: { next_follow_up_at: remind.at.toISOString() } });
      setSaved(remind ? `Saved. We'll remind you ${remind.label.toLowerCase()}.` : "Saved to the timeline.");
      setNote(""); setRemind(null); acts.reload(); lead.reload(); refresh();
    } catch (e) { setErr((e as Error).message); } finally { setBusy(null); }
  };
  const setStatus = async (status: string) => {
    try { await api(`/leads/${id}`, { method: "PATCH", body: { status } }); lead.reload(); } catch (e) { setErr((e as Error).message); }
  };
  const createDeal = async () => {
    if (!l) return;
    setBusy("deal"); setErr(null);
    try {
      await api("/opportunities", { body: { lead_id: id, name: l.title, amount: Number(l.estimated_value || 0), stage: ["new", "contacted"].includes(l.status) ? "qualified" : l.status } });
      setSaved("Deal created. Find it in the Deals tab."); opps.reload(); refresh();
    } catch (e) { setErr((e as Error).message); } finally { setBusy(null); }
  };
  const runAi = async (agent: string, instruction?: string) => {
    setBusy(agent); setErr(null);
    try { setAi(await api<ChatResponse>("/ai/agents/run", { body: { agent_type: agent, lead_id: id, instruction } })); }
    catch (e) { setErr((e as Error).message); } finally { setBusy(null); }
  };

  if (!l) return <View style={[s.screen, s.pad]}><ErrorText error={lead.error} /></View>;
  return (
    <ScrollView style={s.screen} contentContainerStyle={s.pad} keyboardShouldPersistTaps="handled">
      <Stack.Screen options={{ title: c?.name || "Lead" }} />
      <View style={[s.card, { gap: 8 }]}>
        <Text style={s.h1}>{l.title}</Text>
        <Text style={s.muted}>{[c?.name, c?.company].filter(Boolean).join(" · ")}</Text>
        <View style={[s.row, { flexWrap: "wrap" }]}><StagePill stage={l.status} /><PriorityPill p={l.priority} /><Pill text={`Score ${l.score}`} color={C.brand} /></View>
        <Text style={s.body}>Value {money(l.estimated_value)} · {l.source || "unknown source"}</Text>
        <Text style={[s.body, overdue(l.next_follow_up_at) && { color: C.danger }]}>Next follow-up: {when(l.next_follow_up_at)}</Text>
        {l.requirement && <Text style={s.body}>{l.requirement}</Text>}
        <View style={s.row}>
          {c?.phone && <Button title="📞 Call" onPress={() => Linking.openURL(`tel:${c.phone}`)} style={{ flex: 1 }} />}
          {digits && <Button title="WhatsApp" kind="secondary" onPress={() => Linking.openURL(`https://wa.me/${digits}`)} style={{ flex: 1 }} />}
          {c?.email && <Button title="Email" kind="secondary" onPress={() => Linking.openURL(`mailto:${c.email}`)} style={{ flex: 1 }} />}
        </View>
      </View>

      {!["won", "lost"].includes(l.status) && (overdue(l.next_follow_up_at)
        ? <Hint text="Follow-up is overdue. Call or WhatsApp them now, then log what happened below." />
        : !l.next_follow_up_at ? <Hint text="No follow-up planned. Log your next call below and pick a reminder time." /> : null)}
      <Text style={s.label}>Where is this lead now? Tap to update.</Text>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6 }}>
        {STAGES.map((x) => <Pill key={x} text={cap(x)} active={l.status === x} onPress={() => setStatus(x)} />)}
      </ScrollView>

      {opps.data && opps.data.length === 0 && !["new", "lost"].includes(l.status) && (
        <Button kind="secondary" title="+ Create a deal from this lead" onPress={createDeal} loading={busy === "deal"} />
      )}
      {!!opps.data?.length && <Text style={s.muted}>Deal: {opps.data.map((o) => `${o.name} (${cap(o.stage)}, ${money(o.amount)})`).join(", ")}</Text>}

      <View style={[s.card, { gap: 8 }]}>
        <Text style={s.h2}>✦ AI assistant</Text>
        <Text style={s.muted}>Get a quick summary or a ready-to-send message for this lead.</Text>
        <View style={[s.row, { flexWrap: "wrap" }]}>
          <Button title="Summarise" kind="secondary" loading={busy === "lead_assistant"} onPress={() => runAi("lead_assistant")} />
          <Button title="Draft follow-up" kind="secondary" loading={busy === "followup_assistant"} onPress={() => runAi("followup_assistant", "Draft a follow-up email for this lead.")} />
        </View>
        {ai && <Markdown text={ai.reply} />}
        {ai?.proposed_actions.map((a) => <ApprovalCard key={a.id} approval={a} onDone={() => { acts.reload(); lead.reload(); }} />)}
      </View>

      <View style={[s.card, { gap: 8 }]}>
        <Text style={s.h2}>Log a call, message or note</Text>
        <View style={[s.row, { flexWrap: "wrap" }]}>{ACTIVITY_TYPES.map((t) => <Pill key={t} text={cap(t)} active={type === t} onPress={() => setType(t)} />)}</View>
        <Field label={type === "task" ? "What needs to be done?" : "What happened?"} value={note} onChangeText={setNote} multiline placeholder={type === "call" ? "e.g. Spoke to Asha, wants a quote by Friday" : undefined} />
        <Text style={s.label}>Remind me to follow up (optional)</Text>
        <WhenChips value={remind?.label ?? ""} onChange={(label, at) => setRemind(remind?.label === label ? null : { label, at })} />
        <ErrorText error={err} />
        {saved && <Text style={{ color: C.good, fontSize: 13 }}>✓ {saved}</Text>}
        <Button title={remind ? `Save & remind ${remind.label.toLowerCase()}` : "Save"} onPress={log} loading={busy === "log"} disabled={!note.trim()} />
      </View>

      <View style={[s.card, { gap: 10 }]}>
        <Text style={s.h2}>Timeline</Text>
        {acts.data?.length === 0 && <Text style={s.muted}>Nothing logged yet. Everything you save above shows up here.</Text>}
        {acts.data?.map((a) => (
          <View key={a.id} style={{ borderLeftWidth: 2, borderLeftColor: a.completed_at ? C.good : C.border, paddingLeft: 10 }}>
            <Text style={s.body}><Text style={{ fontWeight: "600" }}>{cap(a.activity_type)}</Text> · {a.description}</Text>
            <Text style={s.muted}>{when(a.created_at)}{a.due_at && !a.completed_at ? ` · due ${when(a.due_at)}` : ""}</Text>
          </View>
        ))}
      </View>
    </ScrollView>
  );
}
