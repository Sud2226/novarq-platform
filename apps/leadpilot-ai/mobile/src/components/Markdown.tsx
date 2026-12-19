import { Text, View } from "react-native";
import { s } from "./ui";

function inline(t: string) {
  return t.split(/(\*\*[^*]+\*\*)/g).map((p, i) => (p.startsWith("**") && p.endsWith("**") ? <Text key={i} style={{ fontWeight: "700" }}>{p.slice(2, -2)}</Text> : p));
}

export function Markdown({ text }: { text: string }) {
  return (
    <View style={{ gap: 4 }}>
      {text.split("\n").filter((l, i, arr) => l.trim() || (i > 0 && arr[i - 1].trim())).map((line, i) => {
        const bullet = /^\s*[-*]\s+/.test(line);
        return line.trim() ? (
          <Text key={i} style={[s.body, bullet && { paddingLeft: 10 }]}>{bullet ? "• " : ""}{inline(line.replace(/^\s*[-*]\s+/, ""))}</Text>
        ) : <View key={i} style={{ height: 4 }} />;
      })}
    </View>
  );
}
