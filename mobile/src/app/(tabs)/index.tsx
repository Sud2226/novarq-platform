import { router } from "expo-router";
import { Pressable, RefreshControl, ScrollView, Text, View } from "react-native";
import { Button, ErrorText, PriorityPill, Stat, s } from "../../components/ui";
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
  const k = sum.data;
  return (
    <ScrollView style={s.screen} contentContainerStyle={s.pad} refreshControl={<RefreshControl refreshing={sum.loading} onRefresh={() => { sum.reload(); fu.reload(); }} />}>
      <View>
        <Text style={s.h1}>Hi {user?.full_name.split(" ")[0]} 👋</Text>
        <Text style={s.muted}>{workspace?.name}</Text>
      </View>
      <Button title="+ Quick lead" onPress={() => router.push("/lead/new")} />
      <ErrorText error={sum.error} />
      {k && (
        <View style={{ flexDirection: "row", flexWrap: "wrap", gap: 10 }}>
          <Stat label="Follow-ups due" value={k.follow_ups_due} tone="warn" />
          <Stat label="Overdue tasks" value={k.overdue_activities} tone="warn" />
          <Stat label="Open opportunities" value={k.open_opportunities} />
          <Stat label="Pipeline" value={money(k.pipeline_value)} />
          <Stat label="Total leads" value={k.total_leads} />
          <Stat label="Win rate" value={`${k.conversion_rate}%`} />
        </View>
      )}
      <View style={[s.card, { gap: 10 }]}>
        <Text style={s.h2}>Follow-ups (next 3 days)</Text>
        {fu.data?.leads.length === 0 && <Text style={s.muted}>Nothing due 🎉</Text>}
        {fu.data?.leads.slice(0, 8).map((l) => (
          <Pressable key={l.id} style={[s.row, { justifyContent: "space-between" }]} onPress={() => router.push({ pathname: "/lead/[id]", params: { id: l.id } })}>
              <Text style={[s.body, { flex: 1 }]} numberOfLines={1}>{l.title}</Text>
              <PriorityPill p={l.priority} />
              <Text style={[s.muted, overdue(l.next_follow_up_at) && { color: C.danger, fontWeight: "600" }]}>{when(l.next_follow_up_at)}</Text>
          </Pressable>
        ))}
      </View>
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
