import { router } from "expo-router";
import { useState } from "react";
import { KeyboardAvoidingView, Platform, ScrollView, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { Button, ErrorText, Field, s } from "../components/ui";
import { API_URL } from "../lib/api";
import { useAuth } from "../lib/auth";
import { C } from "../lib/theme";

export default function Login() {
  const { login, register } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [name, setName] = useState("");
  const [biz, setBiz] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true); setErr(null);
    try {
      if (mode === "login") await login(email.trim(), password);
      else await register(name.trim(), email.trim(), password, biz.trim());
      router.replace("/(tabs)");
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <SafeAreaView style={s.screen}>
      <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={{ flex: 1 }}>
        <ScrollView contentContainerStyle={[s.pad, { flexGrow: 1, justifyContent: "center" }]} keyboardShouldPersistTaps="handled">
          <View style={{ alignItems: "center", marginBottom: 12 }}>
            <View style={{ width: 52, height: 52, borderRadius: 14, backgroundColor: C.brand, alignItems: "center", justifyContent: "center" }}><Text style={{ color: "#fff", fontWeight: "800", fontSize: 18 }}>LP</Text></View>
            <Text style={[s.h1, { marginTop: 10 }]}>LeadPilot AI</Text>
            <Text style={s.muted}>Your AI-powered sales operations assistant</Text>
          </View>
          <View style={[s.card, { gap: 12 }]}>
            {mode === "register" && <Field label="Full name" value={name} onChangeText={setName} />}
            {mode === "register" && <Field label="Business name" value={biz} onChangeText={setBiz} />}
            <Field label="Email" value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" autoComplete="email" />
            <Field label="Password" value={password} onChangeText={setPassword} secureTextEntry autoComplete="password" />
            <ErrorText error={err} />
            <Button title={mode === "login" ? "Sign in" : "Create workspace"} onPress={submit} loading={busy} />
            {mode === "login" && <Button kind="secondary" title="Use demo account" onPress={() => { setEmail("owner@demo.leadpilot.app"); setPassword("demo1234"); }} />}
          </View>
          <Text style={[s.muted, { textAlign: "center", color: C.brand, fontSize: 14 }]} onPress={() => setMode(mode === "login" ? "register" : "login")}>
            {mode === "login" ? "New here? Create a workspace" : "Have an account? Sign in"}
          </Text>
          <Text style={[s.muted, { textAlign: "center", fontSize: 11 }]}>Server: {API_URL.replace("/api/v1", "")}</Text>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}
