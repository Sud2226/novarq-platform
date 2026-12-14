import { router } from "expo-router";
import { useState } from "react";
import { ScrollView, View } from "react-native";
import { Button, ErrorText, Field, Pill, s } from "../../components/ui";
import { api } from "../../lib/api";
import type { Lead } from "../../lib/types";

const SOURCES = ["WhatsApp", "Phone", "Walk-in", "Referral", "Website", "Instagram"];

export default function NewLead() {
  const [f, setF] = useState({ title: "", contact_name: "", phone: "", email: "", requirement: "", estimated_value: "", source: "WhatsApp", priority: "medium" });
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (v: string) => setF({ ...f, [k]: v });
  const save = async () => {
    setBusy(true); setErr(null);
    try {
      const tomorrow = new Date(Date.now() + 86400000);
      tomorrow.setHours(10, 0, 0, 0);
      const lead = await api<Lead>("/leads", { body: {
        title: f.title || `Enquiry from ${f.contact_name || "new customer"}`, contact_name: f.contact_name || null, phone: f.phone || null,
        email: f.email || null, requirement: f.requirement || null, source: f.source, priority: f.priority,
        estimated_value: f.estimated_value ? Number(f.estimated_value) : null, next_follow_up_at: tomorrow.toISOString(),
      } });
      router.replace({ pathname: "/lead/[id]", params: { id: lead.id } });
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <ScrollView style={s.screen} contentContainerStyle={s.pad} keyboardShouldPersistTaps="handled">
      <Field label="Customer name" value={f.contact_name} onChangeText={set("contact_name")} autoFocus />
      <Field label="Phone" value={f.phone} onChangeText={set("phone")} keyboardType="phone-pad" />
      <Field label="What do they need?" value={f.title} onChangeText={set("title")} placeholder="e.g. Website redesign" />
      <Field label="Details" value={f.requirement} onChangeText={set("requirement")} multiline />
      <Field label="Estimated value (₹)" value={f.estimated_value} onChangeText={set("estimated_value")} keyboardType="numeric" />
      <Field label="Email (optional)" value={f.email} onChangeText={set("email")} keyboardType="email-address" autoCapitalize="none" />
      <View style={[s.row, { flexWrap: "wrap" }]}>{SOURCES.map((x) => <Pill key={x} text={x} active={f.source === x} onPress={() => set("source")(x)} />)}</View>
      <View style={s.row}>{["low", "medium", "high"].map((p) => <Pill key={p} text={p} active={f.priority === p} onPress={() => set("priority")(p)} />)}</View>
      <ErrorText error={err} />
      <Button title="Save lead (follow-up tomorrow 10:00)" onPress={save} loading={busy} disabled={!f.contact_name && !f.title} />
    </ScrollView>
  );
}
