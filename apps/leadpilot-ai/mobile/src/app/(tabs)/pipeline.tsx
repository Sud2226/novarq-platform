import { router } from "expo-router";
import { useState } from "react";
import { Alert, FlatList, Platform, Pressable, ScrollView, Text, View } from "react-native";
import { EmptyState, ErrorText, Hint, Pill, s } from "../../components/ui";
import { api } from "../../lib/api";
import { cap, money } from "../../lib/format";
import { C, STAGE_COLOR } from "../../lib/theme";
import { STAGES, type Opportunity, type Stage } from "../../lib/types";
import { useApi } from "../../lib/useApi";

export default function Pipeline() {
  const [stage, setStage] = useState<Stage>("qualified");
  const { data, error, loading, reload } = useApi<Opportunity[]>("/opportunities");
  const [err, setErr] = useState<string | null>(null);
  const list = (data ?? []).filter((o) => o.stage === stage);
  const total = list.reduce((a, o) => a + Number(o.amount), 0);

  const move = async (o: Opportunity, to: Stage) => {
    const reason = to === "lost" ? "Marked lost from mobile" : undefined;
    try { await api(`/opportunities/${o.id}/stage`, { method: "PATCH", body: { stage: to, win_loss_reason: reason } }); setErr(null); reload(); }
    catch (e) { setErr((e as Error).message); }
  };
  const chooseStage = (o: Opportunity) => {
    const next = STAGES.filter((x) => x !== o.stage);
    if (Platform.OS === "web") { const i = STAGES.indexOf(o.stage); if (i < 5) move(o, STAGES[i + 1]); return; }
    Alert.alert("Move to stage", o.name, [...next.map((x) => ({ text: cap(x), onPress: () => move(o, x) })), { text: "Cancel", style: "cancel" as const }]);
  };

  return (
    <View style={s.screen}>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ flexGrow: 0 }} contentContainerStyle={{ padding: 12, gap: 8 }}>
        {STAGES.map((x) => {
          const n = (data ?? []).filter((o) => o.stage === x).length;
          return <Pill key={x} text={`${cap(x)} ${n}`} color={STAGE_COLOR[x]} active={x === stage} onPress={() => setStage(x)} />;
        })}
      </ScrollView>
      <View style={{ paddingHorizontal: 12, gap: 4 }}>
        <Text style={s.muted}>{list.length} deal(s) · {money(total)}</Text>
        {!!data?.length && <Hint text="Tap a deal to move it to the next stage. Long-press to open its lead." />}
        <ErrorText error={error || err} />
      </View>
      <FlatList
        data={list}
        keyExtractor={(o) => o.id}
        refreshing={loading}
        onRefresh={reload}
        contentContainerStyle={{ padding: 12, gap: 8 }}
        ListEmptyComponent={loading ? undefined : data && !data.length
          ? <EmptyState icon="📊" title="No deals yet" body="A deal is a lead you're actively trying to close, with a value. Open a lead and tap “+ Deal” to add one." action="Go to leads" onAction={() => router.push("/leads")} />
          : <EmptyState icon="📭" title={`Nothing in ${cap(stage)}`} body="Tap another stage above to see its deals." />}
        renderItem={({ item: o }) => (
          <Pressable style={[s.card, { gap: 4, borderLeftWidth: 4, borderLeftColor: STAGE_COLOR[o.stage] }]} onPress={() => chooseStage(o)} onLongPress={() => o.lead_id && router.push({ pathname: "/lead/[id]", params: { id: o.lead_id } })}>
            <Text style={s.h2}>{o.name}</Text>
            <View style={[s.row, { justifyContent: "space-between" }]}>
              <Text style={{ fontWeight: "700", color: C.text }}>{money(o.amount)}</Text>
              <Text style={s.muted}>{o.owner_name}</Text>
            </View>
            {o.lead_id && <Text style={[s.muted, { color: C.brand }]} onPress={() => router.push({ pathname: "/lead/[id]", params: { id: o.lead_id! } })}>Open lead →</Text>}
          </Pressable>
        )}
      />
    </View>
  );
}
