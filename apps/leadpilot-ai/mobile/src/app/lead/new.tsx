import { router } from "expo-router";
import { useState } from "react";
import { ScrollView, Text, View } from "react-native";
import { Button, ErrorText, Field, Hint, Pill, WhenChips, s } from "../../components/ui";
import { api } from "../../lib/api";
import type { Lead } from "../../lib/types";

const SOURCES = ["WhatsApp", "Phone", "Walk-in", "Referral", "Website", "Instagram"];

export default function NewLead() {
  const [when, setWhen] = useState<{ label: string; at: Date } | null>(null);
  const [f, setF] = useState({ title: "", contact_name: "", phone: "", email: "", requirement: "", estimated_value: "", source: "WhatsApp", priority: "medium" });
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (v: string) => setF({ ...f, [k]: v });
  const save = async () => {
    setBusy(true); setErr(null);
    try {
      const tomorrow = new Date(Date.now() + 86400000);
      tomorrow.setHours(10, 0, 0, 0);
      const followUp = when?.at ?? tomorrow;
      const lead = await api<Lead>("/leads", { body: {
        title: f.title || `Enquiry from ${f.contact_name || "new customer"}`, contact_name: f.contact_name || null, phone: f.phone || null,
        email: f.email || null, requirement: f.requirement || null, source: f.source, priority: f.priority,
        estimated_value: f.estimated_value ? Number(f.estimated_value) : null, next_follow_up_at: followUp.toISOString(),
      } });
      router.replace({ pathname: "/lead/[id]", params: { id: lead.id } });
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <ScrollView style={s.screen} contentContainerStyle={s.pad} keyboardShouldPersistTaps="handled">
      <Hint text="Only a name or what they need is required. You can add details later." />
      <Field label="Customer name" value={f.contact_name} onChangeText={set("contact_name")} autoFocus placeholder="e.g. Asha Rao" />
      <Field label="Phone" value={f.phone} onChangeText={set("phone")} keyboardType="phone-pad" placeholder="+91…" />
      <Field label="What do they need?" value={f.title} onChangeText={set("title")} placeholder="e.g. Website redesign" />
      <Field label="Details (optional)" value={f.requirement} onChangeText={set("requirement")} multiline placeholder="Notes from the conversation" />
      <Field label="Estimated value in ₹ (optional)" value={f.estimated_value} onChangeText={set("estimated_value")} keyboardType="numeric" />
      <Field label="Email (optional)" value={f.email} onChangeText={set("email")} keyboardType="email-address" autoCapitalize="none" />
      <Text style={s.label}>How did they contact you?</Text>
      <View style={[s.row, { flexWrap: "wrap" }]}>{SOURCES.map((x) => <Pill key={x} text={x} active={f.source === x} onPress={() => set("source")(x)} />)}</View>
      <Text style={s.label}>How urgent?</Text>
      <View style={s.row}>{["low", "medium", "high"].map((p) => <Pill key={p} text={p} active={f.priority === p} onPress={() => set("priority")(p)} />)}</View>
      <Text style={s.label}>When should we remind you to follow up?</Text>
      <WhenChips value={when?.label ?? "Tomorrow 10 AM"} onChange={(label, at) => setWhen({ label, at })} />
      <ErrorText error={err} />
      <Button title={`Save lead · remind me ${(when?.label ?? "Tomorrow 10 AM").toLowerCase()}`} onPress={save} loading={busy} disabled={!f.contact_name && !f.title} />
    </ScrollView>
  );
}
