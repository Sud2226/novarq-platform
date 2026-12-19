import { router } from "expo-router";
import { useState } from "react";
import { Pressable, RefreshControl, ScrollView, Text, View } from "react-native";
import { api } from "../../lib/api";
import { useOnboarding } from "../../lib/onboarding";
import { Button, ErrorText, Hint, PriorityPill, Stat, s } from "../../components/ui";
import { useAuth } from "../../lib/auth";
import { money, overdue, when } from "../../lib/format";
import { C } from "../../lib/theme";
import type { Summary } from "../../lib/types";
import { useApi } from "../../lib/useApi";

interface FollowUps { leads: { id: string; title: string; next_follow_up_at: string; overdue: boolean; priority: string }[] }

export default function Home() {
  const { user, workspace, workspaces, switchWorkspace, logout } = useAuth();
  const sum = useApi<Summary>(workspace ? "/dashboard/summary" : null);
  const fu = useApi<FollowUps>(workspace ? "/dashboard/follow-ups?days=3" : null);
  const ob = useOnboarding();
  const [loadingSample, setLoadingSample] = useState(false);
  const [sampleErr, setSampleErr] = useState<string | null>(null);
  const k = sum.data;
  const empty = !!k && k.total_leads === 0;
  const reloadAll = () => { sum.reload(); fu.reload(); ob.refresh(); };
  const loadSample = async () => {
    setLoadingSample(true); setSampleErr(null);
    try { await api("/dashboard/sample-data", { method: "POST" }); reloadAll(); }
    catch (e) { setSampleErr((e as Error).message); } finally { setLoadingSample(false); }
  };
  const todo: { text: string; go: () => void; tone: string }[] = [];
  if (ob.data?.overdue_activities) todo.push({ text: `${ob.data.overdue_activities} overdue task(s) — open Tasks`, go: () => router.push("/tasks"), tone: C.danger });
  if (k?.follow_ups_due) todo.push({ text: `${k.follow_ups_due} lead(s) to follow up today`, go: () => router.push("/leads"), tone: C.warn });
  if (ob.data?.pending_approvals) todo.push({ text: `${ob.data.pending_approvals} AI suggestion(s) waiting for your OK`, go: () => router.push("/ai"), tone: C.brand });
  const STEP_LABEL: Record<string, string> = { lead: "Add your first lead", activity: "Log a call or set a reminder", opportunity: "Create a deal", ai: "Ask the AI a question", approval: "Approve an AI suggestion", team: "Invite your team (on the web app)" };
  return (
    <ScrollView style={s.screen} contentContainerStyle={s.pad} refreshControl={<RefreshControl refreshing={sum.loading} onRefresh={reloadAll} />}>
      <View>
        <Text style={s.h1}>Hi {user?.full_name.split(" ")[0]} 👋</Text>
        <Text style={s.muted}>{workspace?.name}</Text>
      </View>
      <ErrorText error={sum.error} />
      {empty && (
        <View style={[s.card, { gap: 10, backgroundColor: C.brand, borderColor: C.brand }]}>
          <Text style={{ color: "#fff", fontSize: 17, fontWeight: "700" }}>Welcome to LeadPilot 👋</Text>
          <Text style={{ color: "#ffffffd9", fontSize: 13, lineHeight: 19 }}>Your workspace is empty. Add the first customer who contacted you, or load sample data to see how everything works.</Text>
          <Button kind="secondary" title="+ Add my first lead" onPress={() => router.push("/lead/new")} />
          <Pressable onPress={loadSample} disabled={loadingSample} style={{ alignItems: "center", paddingVertical: 6 }}><Text style={{ color: "#fff", fontWeight: "600" }}>{loadingSample ? "Loading…" : "Load sample data"}</Text></Pressable>
          <ErrorText error={sampleErr} />
        </View>
      )}
      {!empty && <Button title="+ Quick lead" onPress={() => router.push("/lead/new")} />}
      {!empty && todo.length > 0 && (
        <View style={[s.card, { gap: 8 }]}>
          <Text style={s.h2}>What to do now</Text>
          {todo.map((t) => (
            <Pressable key={t.text} onPress={t.go} style={[s.row, { paddingVertical: 4 }]}>
              <View style={{ width: 8, height: 8, borderRadius: 4, backgroundColor: t.tone }} />
              <Text style={[s.body, { flex: 1 }]}>{t.text}</Text>
              <Text style={{ color: C.muted }}>›</Text>
            </Pressable>
          ))}
        </View>
      )}
      {ob.data && ob.data.completed < ob.data.total && (
        <View style={[s.card, { gap: 8 }]}>
          <Text style={s.h2}>Getting started · {ob.data.completed}/{ob.data.total}</Text>
          <View style={{ height: 6, borderRadius: 3, backgroundColor: C.border }}><View style={{ height: 6, borderRadius: 3, backgroundColor: C.brand, width: `${(ob.data.completed / ob.data.total) * 100}%` }} /></View>
          {ob.data.steps.map((st) => (
            <Text key={st.key} style={[s.body, st.done && { color: C.muted, textDecorationLine: "line-through" }]}>{st.done ? "✓" : "○"}  {STEP_LABEL[st.key] ?? st.key}</Text>
          ))}
        </View>
      )}
      {k && !empty && (
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 10 }}>
          <Stat label="Follow-ups due" value={k.follow_ups_due} tone="warn" />
          <Stat label="Overdue tasks" value={k.overdue_activities} tone="warn" />
          <Stat label="Open deals" value={k.open_opportunities} />
          <Stat label="Pipeline" value={money(k.pipeline_value)} />
          <Stat label="Total leads" value={k.total_leads} />
          <Stat label="Win rate" value={`${k.conversion_rate}%`} />
        </View>
      )}
      {!empty && <View style={[s.card, { gap: 10 }]}>
        <Text style={s.h2}>Follow-ups (next 3 days)</Text>
        {fu.data?.leads.length === 0 && <Text style={s.muted}>You're all caught up 🎉</Text>}
        {fu.data?.leads.slice(0, 8).map((l) => (
          <Pressable key={l.id} style={[s.row, { justifyContent: "space-between" }]} onPress={() => router.push({ pathname: "/lead/[id]", params: { id: l.id } })}>
              <Text style={[s.body, { flex: 1 }]} numberOfLines={1}>{l.title}</Text>
              <PriorityPill p={l.priority} />
              <Text style={[s.muted, overdue(l.next_follow_up_at) && { color: C.danger, fontWeight: "600" }]}>{when(l.next_follow_up_at)}</Text>
          </Pressable>
        ))}
      </View>}
      {!empty && <Hint text="Pull down to refresh. Tap a lead to call, WhatsApp or log what happened." />}
      {workspaces.length > 1 && (
        <View style={[s.card, { gap: 8 }]}>
          <Text style={s.h2}>Workspace</Text>
          {workspaces.map((w) => <Text key={w.id} style={[s.body, w.id === workspace?.id && { color: C.brand, fontWeight: "700" }]} onPress={() => switchWorkspace(w.id)}>{w.name}</Text>)}
        </View>
      )}
      <Button kind="secondary" title="Sign out" onPress={async () => { await logout(); router.replace("/login"); }} />
    </ScrollView>
  );
}
