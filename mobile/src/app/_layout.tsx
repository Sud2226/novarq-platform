import { Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { AuthProvider, useAuth } from "../lib/auth";
import { OnboardingProvider } from "../lib/onboarding";
import { C } from "../lib/theme";

export default function RootLayout() {
  return (
    <SafeAreaProvider>
      <AuthProvider>
        <Onboarding>
        <StatusBar style="dark" />
        <Stack screenOptions={{ headerTintColor: C.brand, headerTitleStyle: { color: C.text }, contentStyle: { backgroundColor: C.bg } }}>
          <Stack.Screen name="index" options={{ headerShown: false }} />
          <Stack.Screen name="login" options={{ headerShown: false }} />
          <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
          <Stack.Screen name="lead/[id]" options={{ title: "Lead" }} />
          <Stack.Screen name="lead/new" options={{ title: "Quick lead", presentation: "modal" }} />
        </Stack>
        </Onboarding>
      </AuthProvider>
    </SafeAreaProvider>
  );
}

function Onboarding({ children }: { children: React.ReactNode }) {
  const { workspace } = useAuth();
  return <OnboardingProvider enabled={!!workspace}>{children}</OnboardingProvider>;
}
