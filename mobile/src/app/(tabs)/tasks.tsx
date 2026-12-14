import { router } from "expo-router";
import { useState } from "react";
import { FlatList, Pressable, Text, View } from "react-native";
import { Empty, ErrorText, Pill, s } from "../../components/ui";
import { api } from "../../lib/api";
import { cap, overdue, when } from "../../lib/format";
import { C } from "../../lib/theme";
import type { Activity } from "../../lib/types";
import { useApi } from "../../lib/useApi";

const VIEWS = [["today", "Today"], ["overdue", "Overdue"], ["upcoming", "Upcoming"], ["completed", "Done"]] as const;

export default function Tasks() {
  const [view, setView] = useState<string>("today");
  const { data, error, loading, reload, setData } = useApi<Activity[]>(`/activities?view=${view}&mine=true`);
  const complete = async (a: Activity) => {
    setData((data ?? []).map((x) => (x.id === a.id ? { ...x, completed_at: new Date().toISOString() } : x)));
    await api(`/activities/${a.id}/complete`, { method: "POST" }).catch(() => reload());
  };
  return (
    <View style={s.screen}>
      <View style={[s.row, { padding: 12 }]}>{VIEWS.map(([k, l]) => <Pill key={k} text={l} active={view === k} onPress={() => setView(k)} />)}</View>
      <ErrorText error={error} />
      <FlatList
        data={data ?? []}
        keyExtractor={(a) => a.id}
        refreshing={loading}
        onRefresh={reload}
        contentContainerStyle={{ paddingHorizontal: 12, paddingBottom: 24, gap: 8 }}
        ListEmptyComponent={!loading ? <Empty text="No tasks here." /> : undefined}
        renderItem={({ item: a }) => (
          <View style={[s.card, s.row, { alignItems: "flex-start" }]}>
            <Pressable accessibilityLabel="Mark done" onPress={() => !a.completed_at && complete(a)} hitSlop={10}
              style={{ width: 24, height: 24, borderRadius: 12, borderWidth: 2, borderColor: a.completed_at ? C.good : C.border, backgroundColor: a.completed_at ? C.good : "transparent", alignItems: "center", justifyContent: "center", marginTop: 2 }}>
              {a.completed_at && <Text style={{ color: "#fff", fontSize: 12 }}>✓</Text>}
            </Pressable>
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={[s.body, a.completed_at && { color: C.muted, textDecorationLine: "line-through" }]}><Text style={{ fontWeight: "600" }}>{cap(a.activity_type)}</Text> · {a.description}</Text>
              {a.lead_title && <Text style={[s.muted, { color: C.brand }]} onPress={() => router.push({ pathname: "/lead/[id]", params: { id: a.lead_id! } })}>{a.lead_title}</Text>}
              {a.due_at && <Text style={[s.muted, !a.completed_at && overdue(a.due_at) && { color: C.danger }]}>Due {when(a.due_at)}</Text>}
            </View>
          </View>
        )}
      />
    </View>
  );
}
