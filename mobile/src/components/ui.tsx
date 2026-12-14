import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View, type TextInputProps, type ViewStyle } from "react-native";
import { C, STAGE_COLOR } from "../lib/theme";
import { cap } from "../lib/format";

export const s = StyleSheet.create({
  screen: { flex: 1, backgroundColor: C.bg },
  pad: { padding: 16, gap: 12 },
  card: { backgroundColor: C.card, borderRadius: 14, borderWidth: StyleSheet.hairlineWidth, borderColor: C.border, padding: 14 },
  h1: { fontSize: 22, fontWeight: "700", color: C.text },
  h2: { fontSize: 15, fontWeight: "600", color: C.text },
  body: { fontSize: 14, color: C.text, lineHeight: 20 },
  muted: { fontSize: 12, color: C.muted },
  row: { flexDirection: "row", alignItems: "center", gap: 8 },
  input: { backgroundColor: "#fff", borderWidth: 1, borderColor: C.border, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 10, fontSize: 15, color: C.text },
  label: { fontSize: 12, color: C.muted, marginBottom: 4, fontWeight: "500" },
  error: { color: C.danger, fontSize: 13 },
});

export function Button({ title, onPress, kind = "primary", disabled, loading, style }: { title: string; onPress: () => void; kind?: "primary" | "secondary" | "danger"; disabled?: boolean; loading?: boolean; style?: ViewStyle }) {
  const bg = kind === "primary" ? C.brand : kind === "danger" ? C.danger : "#fff";
  const fg = kind === "secondary" ? C.text : "#fff";
  return (
    <Pressable accessibilityRole="button" onPress={onPress} disabled={disabled || loading}
      style={({ pressed }) => [{ backgroundColor: bg, borderRadius: 10, paddingVertical: 11, paddingHorizontal: 14, alignItems: "center", borderWidth: kind === "secondary" ? 1 : 0, borderColor: C.border, opacity: disabled ? 0.5 : pressed ? 0.85 : 1 }, style]}>
      {loading ? <ActivityIndicator color={fg} /> : <Text style={{ color: fg, fontWeight: "600", fontSize: 14 }}>{title}</Text>}
    </Pressable>
  );
}

export function Field({ label, ...props }: TextInputProps & { label: string }) {
  return (
    <View>
      <Text style={s.label}>{label}</Text>
      <TextInput placeholderTextColor={C.faint} style={[s.input, props.multiline && { minHeight: 80, textAlignVertical: "top" }]} {...props} />
    </View>
  );
}

export function Pill({ text, color = C.muted, active, onPress }: { text: string; color?: string; active?: boolean; onPress?: () => void }) {
  const inner = (
    <View style={{ borderRadius: 999, paddingHorizontal: 10, paddingVertical: 4, backgroundColor: active ? C.brand : color + "1A" }}>
      <Text style={{ fontSize: 12, fontWeight: "600", color: active ? "#fff" : color }}>{text}</Text>
    </View>
  );
  return onPress ? <Pressable onPress={onPress} hitSlop={6}>{inner}</Pressable> : inner;
}

export const StagePill = ({ stage }: { stage: string }) => <Pill text={cap(stage)} color={STAGE_COLOR[stage]} />;
export const PriorityPill = ({ p }: { p: string }) => <Pill text={cap(p)} color={p === "high" ? C.danger : p === "medium" ? C.warn : C.muted} />;

export function Stat({ label, value, tone }: { label: string; value: string | number; tone?: "warn" }) {
  return (
    <View style={[s.card, { flex: 1, minWidth: "45%" }]}>
      <Text style={s.muted}>{label}</Text>
      <Text style={{ fontSize: 22, fontWeight: "700", color: tone === "warn" && value ? C.danger : C.text, marginTop: 2 }}>{value}</Text>
    </View>
  );
}

export const ErrorText = ({ error }: { error: string | null }) => (error ? <Text style={s.error}>{error}</Text> : null);
export const Empty = ({ text }: { text: string }) => <Text style={[s.muted, { textAlign: "center", paddingVertical: 24 }]}>{text}</Text>;

/** Friendly empty screen: what this is, and the one thing to do next. */
export function EmptyState({ icon, title, body, action, onAction }: { icon: string; title: string; body: string; action?: string; onAction?: () => void }) {
  return (
    <View style={{ alignItems: "center", paddingVertical: 32, paddingHorizontal: 16, gap: 6 }}>
      <Text style={{ fontSize: 34 }}>{icon}</Text>
      <Text style={[s.h2, { textAlign: "center" }]}>{title}</Text>
      <Text style={[s.muted, { textAlign: "center", fontSize: 13, lineHeight: 18 }]}>{body}</Text>
      {action && onAction && <Button title={action} onPress={onAction} style={{ marginTop: 8, alignSelf: "stretch" }} />}
    </View>
  );
}

/** One-line explainer shown at the top of a screen. */
export const Hint = ({ text }: { text: string }) => (
  <View style={{ backgroundColor: C.brand + "12", borderRadius: 10, paddingHorizontal: 12, paddingVertical: 8 }}>
    <Text style={{ fontSize: 12, color: C.text, lineHeight: 17 }}>💡 {text}</Text>
  </View>
);

const at = (days: number, hour = 10) => { const d = new Date(); d.setDate(d.getDate() + days); d.setHours(hour, 0, 0, 0); return d; };
export const WHEN_PRESETS: [string, () => Date][] = [
  ["Today 5 PM", () => at(0, 17)],
  ["Tomorrow 10 AM", () => at(1)],
  ["In 3 days", () => at(3)],
  ["Next week", () => at(7)],
];

/** Tap-to-pick follow-up time chips (no date picker needed). */
export function WhenChips({ value, onChange }: { value: string; onChange: (label: string, d: Date) => void }) {
  return (
    <View style={[s.row, { flexWrap: "wrap" }]}>
      {WHEN_PRESETS.map(([label, fn]) => <Pill key={label} text={label} active={value === label} onPress={() => onChange(label, fn())} />)}
    </View>
  );
}
