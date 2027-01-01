import React from "react";
import { Composition } from "remotion";
import { TitleCard, TitleCardProps } from "./TitleCard";

const defaultProps: TitleCardProps = {
  title: "Video Editing Toolkit",
  subtitle: "Automated Motion Graphics via Remotion",
  accentColor: "#cba6f7",
};

export const Root: React.FC = () => {
  return (
    <>
      <Composition
        id="YouTubeTitle"
        component={TitleCard}
        durationInFrames={120}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={defaultProps}
      />
      <Composition
        id="ReelsIntro"
        component={TitleCard}
        durationInFrames={120}
        fps={30}
        width={1080}
        height={1920}
        defaultProps={{
          ...defaultProps,
          title: "Reels / Shorts Intro",
          subtitle: "1080x1920 Vertical Template",
        }}
      />
    </>
  );
};
