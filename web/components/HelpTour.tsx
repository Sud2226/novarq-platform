"use client";
import { useState } from "react";
import { Modal } from "./ui";

const STEPS = [
  { icon: "◎", title: "Leads are your enquiries", body: "Every WhatsApp message, call or form enquiry becomes a lead. Add the customer, what they need and when to follow up. LeadPilot scores each lead from 0 to 100 so you know who to call first." },
  { icon: "✓", title: "Never miss a follow-up", body: "Log calls, meetings and notes on a lead, and set a due date for the next step. Activities shows what's due today and what's overdue, and the red badge in the menu counts overdue tasks." },
  { icon: "▥", title: "Track deals on the board", body: "When a lead turns into a real deal, add an Opportunity with its value. Drag cards across stages (New → Won). Marking a deal Lost asks for a reason, so you can learn from it." },
  { icon: "✦", title: "Ask the AI copilot", body: "Ask questions in plain English, like “Which leads need follow-up?”. The copilot only sees what you're allowed to see. When it wants to change something, it shows a proposal card and waits for you to press Approve." },
  { icon: "≡", title: "Stay in control", body: "Reports shows your numbers and an audit log of every change, including what the AI did and who approved it. Invite your team in Settings and give each person a role." },
];

export function HelpTour({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [i, setI] = useState(0);
  const s = STEPS[i];
  const close = () => { setI(0); onClose(); };
  return (
    <Modal open={open} onClose={close} title="How LeadPilot works">
      <div className="flex gap-4">
        <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-2xl text-brand-600">{s.icon}</div>
        <div>
          <h3 className="font-semibold">{s.title}</h3>
          <p className="mt-1 text-sm leading-relaxed text-slate-600">{s.body}</p>
        </div>
      </div>
      <div className="mt-6 flex items-center justify-between">
        <div className="flex gap-1.5" aria-label={`Step ${i + 1} of ${STEPS.length}`}>
          {STEPS.map((_, k) => <span key={k} className={`h-1.5 w-6 rounded-full ${k <= i ? "bg-brand-600" : "bg-slate-200"}`} />)}
        </div>
        <div className="flex gap-2">
          {i > 0 && <button className="btn-ghost" onClick={() => setI(i - 1)}>Back</button>}
          {i < STEPS.length - 1 ? <button className="btn-primary" onClick={() => setI(i + 1)}>Next</button> : <button className="btn-primary" onClick={close}>Got it</button>}
        </div>
      </div>
    </Modal>
  );
}
