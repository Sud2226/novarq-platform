"use client";

import { useParams } from "next/navigation";
import { Empty } from "@/components/ui";
import { STEPS, useProject } from "@/components/studio";
import Brief from "@/components/steps/brief";
import Research from "@/components/steps/research";
import Story from "@/components/steps/story";
import Storyboard from "@/components/steps/storyboard";
import Media from "@/components/steps/media";
import Editor from "@/components/steps/editor";
import Preview from "@/components/steps/preview";
import Package from "@/components/steps/package";
import ImageStudio from "@/components/image-studio";

export default function Step() {
  const { step } = useParams<{ step: string }>();
  const { p } = useProject();
  if (!STEPS[p.format].some((s) => s[0] === step)) return <Empty>This project has no such step.</Empty>;
  const Screen = { brief: Brief, research: Research, story: Story, storyboard: Storyboard, media: Media, editor: Editor, preview: Preview, package: Package }[step];
  return step === "image" ? <ImageStudio project={p} /> : Screen ? <Screen /> : null;
}
