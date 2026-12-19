import { useRef, useState } from "react";
import { KeyboardAvoidingView, Platform, Pressable, ScrollView, Text, TextInput, View, type ScrollViewInstance } from "react-native";
import { ApprovalCard } from "../../components/Approval";
import { Markdown } from "../../components/Markdown";
import { Button, ErrorText, s } from "../../components/ui";
import { api } from "../../lib/api";
import { C } from "../../lib/theme";
import type { Approval, ChatResponse } from "../../lib/types";

interface Msg { role: "user" | "assistant"; content: string; actions?: Approval[] }
const PROMPTS = ["Which leads need follow-up?", "Identify leads that need attention and create follow-up tasks", "Summarise my sales pipeline", "Summarise today's sales activities"];

export default function AI() {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const scroll = useRef<ScrollViewInstance>(null);

  const send = async (text: string) => {
    if (!text.trim() || busy) return;
    const history = msgs.map(({ role, content }) => ({ role, content })).slice(-10);
    setMsgs((m) => [...m, { role: "user", content: text }]);
    setInput(""); setBusy(true); setErr(null);
    try {
      const r = await api<ChatResponse>("/ai/copilot/chat", { body: { message: text, history } });
      setMsgs((m) => [...m, { role: "assistant", content: r.reply, actions: r.proposed_actions }]);
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };

  return (
    <KeyboardAvoidingView style={s.screen} behavior={Platform.OS === "ios" ? "padding" : undefined} keyboardVerticalOffset={90}>
      <ScrollView ref={scroll} contentContainerStyle={[s.pad, { paddingBottom: 24 }]} onContentSizeChange={() => scroll.current?.scrollToEnd({ animated: true })}>
        {!msgs.length && (
          <View style={{ gap: 8 }}>
            <View style={[s.card, { gap: 6 }]}>
              <Text style={s.h2}>How it works</Text>
              <Text style={s.body}>1. Ask in plain words, like “who should I call today?”</Text>
              <Text style={s.body}>2. I look up only the data your role can see.</Text>
              <Text style={s.body}>3. If I suggest a change, nothing happens until you tap Approve.</Text>
            </View>
            <Text style={[s.muted, { marginTop: 4 }]}>Try one of these:</Text>
            {PROMPTS.map((p) => (
              <Pressable key={p} onPress={() => send(p)} style={[s.card, { paddingVertical: 10 }]}><Text style={[s.body, { color: C.brand }]}>{p}</Text></Pressable>
            ))}
          </View>
        )}
        {msgs.map((m, i) => (
          <View key={i} style={{ alignItems: m.role === "user" ? "flex-end" : "flex-start", gap: 8 }}>
            <View style={{ maxWidth: "88%", borderRadius: 16, padding: 12, backgroundColor: m.role === "user" ? C.brand : "#eef2f7" }}>
              {m.role === "user" ? <Text style={{ color: "#fff", fontSize: 14 }}>{m.content}</Text> : <Markdown text={m.content} />}
            </View>
            {m.actions?.map((a) => <View key={a.id} style={{ width: "100%" }}><ApprovalCard approval={a} /></View>)}
          </View>
        ))}
        {busy && <Text style={s.muted}>Thinking…</Text>}
        <ErrorText error={err} />
      </ScrollView>
      <View style={[s.row, { padding: 10, borderTopWidth: 1, borderTopColor: C.border, backgroundColor: "#fff" }]}>
        <TextInput style={[s.input, { flex: 1 }]} placeholder="Ask a question…" placeholderTextColor={C.faint} value={input} onChangeText={setInput} onSubmitEditing={() => send(input)} returnKeyType="send" />
        <Button title="Send" onPress={() => send(input)} disabled={!input.trim() || busy} />
      </View>
    </KeyboardAvoidingView>
  );
}
