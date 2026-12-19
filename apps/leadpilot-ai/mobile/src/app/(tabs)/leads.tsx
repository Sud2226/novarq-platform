import { router } from "expo-router";
import { useEffect, useState } from "react";
import { FlatList, Pressable, Text, TextInput, View } from "react-native";
import { EmptyState, ErrorText, Pill, PriorityPill, StagePill, s } from "../../components/ui";
import { money, overdue, when } from "../../lib/format";
import { C } from "../../lib/theme";
import type { Lead } from "../../lib/types";
import { useApi } from "../../lib/useApi";

const FILTERS = [["", "All"], ["overdue", "Overdue"], ["today", "Today"], ["none", "No follow-up"]] as const;

export default function Leads() {
  const [q, setQ] = useState("");
  const [dq, setDq] = useState("");
  const [fu, setFu] = useState("");
  useEffect(() => { const t = setTimeout(() => setDq(q), 300); return () => clearTimeout(t); }, [q]);
  const path = `/leads?limit=100&sort=score${dq ? `&q=${encodeURIComponent(dq)}` : ""}${fu ? `&follow_up=${fu}` : ""}`;
  const { data, error, loading, reload } = useApi<{ items: Lead[]; total: number }>(path);
  return (
    <View style={s.screen}>
      <View style={{ padding: 12, gap: 8 }}>
        <TextInput style={s.input} placeholder="Search by name, business or phone…" placeholderTextColor={C.faint} value={q} onChangeText={setQ} />
        <View style={[s.row, { flexWrap: "wrap" }]}>{FILTERS.map(([k, label]) => <Pill key={k} text={label} active={fu === k} onPress={() => setFu(k)} />)}</View>
        <ErrorText error={error} />
      </View>
      <FlatList
        data={data?.items ?? []}
        keyExtractor={(l) => l.id}
        refreshing={loading}
        onRefresh={reload}
        contentContainerStyle={{ paddingHorizontal: 12, paddingBottom: 96, gap: 8 }}
        ListEmptyComponent={loading ? undefined : dq || fu
          ? <EmptyState icon="🔍" title="No leads match" body="Try another search or filter." action="Show all leads" onAction={() => { setQ(""); setFu(""); }} />
          : <EmptyState icon="👋" title="No leads yet" body="A lead is anyone who might buy from you. Add the next customer who calls or messages you, and we'll remind you to follow up." action="+ Add a lead" onAction={() => router.push("/lead/new")} />}
        renderItem={({ item: l }) => (
          <Pressable style={[s.card, { gap: 6 }]} onPress={() => router.push({ pathname: "/lead/[id]", params: { id: l.id } })}>
            <View style={[s.row, { justifyContent: "space-between" }]}>
              <Text style={[s.h2, { flex: 1 }]} numberOfLines={1}>{l.title}</Text>
              <Text style={{ fontWeight: "700", color: l.score >= 60 ? C.good : l.score >= 30 ? C.warn : C.muted }}>{l.score}</Text>
            </View>
            <Text style={s.muted} numberOfLines={1}>{[l.contact?.name, l.contact?.company].filter(Boolean).join(" · ") || "No contact"}</Text>
            <View style={[s.row, { flexWrap: "wrap" }]}>
              <StagePill stage={l.status} /><PriorityPill p={l.priority} />
              <Text style={s.muted}>{money(l.estimated_value)}</Text>
              {l.next_follow_up_at && <Text style={[s.muted, overdue(l.next_follow_up_at) && { color: C.danger }]}>⏰ {when(l.next_follow_up_at)}</Text>}
            </View>
          </Pressable>
        )}
      />
      <Pressable accessibilityLabel="New lead" onPress={() => router.push("/lead/new")}
        style={{ position: "absolute", right: 20, bottom: 24, width: 56, height: 56, borderRadius: 28, backgroundColor: C.brand, alignItems: "center", justifyContent: "center", elevation: 4, shadowColor: "#000", shadowOpacity: 0.2, shadowRadius: 6, shadowOffset: { width: 0, height: 2 } }}>
        <Text style={{ color: "#fff", fontSize: 28, marginTop: -2 }}>+</Text>
      </Pressable>
    </View>
  );
}
