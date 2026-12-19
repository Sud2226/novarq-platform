import { Redirect } from "expo-router";
import { Tabs } from "expo-router/tabs";
import { Text, type ColorValue } from "react-native";
import { useAuth } from "../../lib/auth";
import { useOnboarding } from "../../lib/onboarding";
import { C } from "../../lib/theme";

const icon = (glyph: string) => ({ color }: { color: ColorValue }) => <Text style={{ color, fontSize: 18 }}>{glyph}</Text>;
const badge = (n?: number) => (n ? (n > 99 ? "99+" : n) : undefined);

function TabBar() {
  const { data, refresh } = useOnboarding();
  return (
    <Tabs screenOptions={{ tabBarActiveTintColor: C.brand, headerTitleStyle: { color: C.text } }} screenListeners={{ focus: refresh }}>
      <Tabs.Screen name="index" options={{ title: "Home", tabBarIcon: icon("◧") }} />
      <Tabs.Screen name="leads" options={{ title: "Leads", tabBarIcon: icon("◎") }} />
      <Tabs.Screen name="pipeline" options={{ title: "Deals", headerTitle: "Deals pipeline", tabBarIcon: icon("▥") }} />
      <Tabs.Screen name="tasks" options={{ title: "Tasks", headerTitle: "My tasks", tabBarIcon: icon("✓"), tabBarBadge: badge(data?.overdue_activities) }} />
      <Tabs.Screen name="ai" options={{ title: "AI", headerTitle: "AI assistant", tabBarIcon: icon("✦"), tabBarBadge: badge(data?.pending_approvals), tabBarBadgeStyle: { backgroundColor: C.warn } }} />
    </Tabs>
  );
}

export default function TabsLayout() {
  const { user, loading } = useAuth();
  if (!loading && !user) return <Redirect href="/login" />;
  return <TabBar />;
}
