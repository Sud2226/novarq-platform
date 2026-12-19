import { useOnboarding } from "../lib/onboarding";
import { useState } from "react";
import { Text, View } from "react-native";
import { api } from "../lib/api";
import { cap, when } from "../lib/format";
import { C } from "../lib/theme";
import type { Approval } from "../lib/types";
import { Button, ErrorText, Pill, s } from "./ui";

export function ApprovalCard({ approval, onDone }: { approval: Approval; onDone?: () => void }) {
  const { refresh } = useOnboarding();
  const [a, setA] = useState(approval);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const decide = async (verb: "approve" | "reject") => {
    setBusy(true); setErr(null);
    try { setA(await api<Approval>(`/ai/approvals/${a.id}/${verb}`, { method: "POST" })); refresh(); onDone?.(); }
    catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <View style={[s.card, { borderColor: "#fcd34d", backgroundColor: "#fffbeb", gap: 8 }]}>
      <View style={[s.row, { justifyContent: "space-between" }]}>
        <Text style={[s.muted, { fontWeight: "700" }]}>AI SUGGESTS · {cap(a.action_name).toUpperCase()}</Text>
        <Pill text={cap(a.status)} color={a.status === "executed" ? C.good : a.status === "pending" ? C.warn : C.muted} />
      </View>
      <Text style={s.body}>{a.preview}</Text>
      <ErrorText error={err} />
      {a.status === "pending" && (
        <View style={s.row}>
          <Button title="Approve" onPress={() => decide("approve")} loading={busy} style={{ flex: 1 }} />
          <Button title="Reject" kind="secondary" onPress={() => decide("reject")} disabled={busy} style={{ flex: 1 }} />
        </View>
      )}
      {a.status === "pending" && <Text style={s.muted}>Nothing has changed yet. Approve to apply it, or reject to discard. Expires {when(a.expires_at)}</Text>}
    </View>
  );
}
