import { Redirect } from "expo-router";
import { Tabs } from "expo-router/tabs";
import { Text, type ColorValue } from "react-native";
import { useAuth } from "../../lib/auth";
import { C } from "../../lib/theme";

const icon = (glyph: string) => ({ color }: { color: ColorValue }) => <Text style={{ color, fontSize: 18 }}>{glyph}</Text>;

export default function TabsLayout() {
  const { user, loading } = useAuth();
  if (!loading && !user) return <Redirect href="/login" />;
  return (
    <Tabs screenOptions={{ tabBarActiveTintColor: C.brand, headerTitleStyle: { color: C.text } }}>
      <Tabs.Screen name="index" options={{ title: "Home", tabBarIcon: icon("◧") }} />
      <Tabs.Screen name="leads" options={{ title: "Leads", tabBarIcon: icon("◎") }} />
      <Tabs.Screen name="pipeline" options={{ title: "Pipeline", tabBarIcon: icon("▥") }} />
      <Tabs.Screen name="tasks" options={{ title: "Tasks", tabBarIcon: icon("✓") }} />
      <Tabs.Screen name="ai" options={{ title: "AI", tabBarIcon: icon("✦") }} />
    </Tabs>
  );
}
