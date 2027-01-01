import React from "react";
import {
  AbsoluteFill,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

export type TitleCardProps = {
  title: string;
  subtitle: string;
  accentColor: string;
};

export const TitleCard: React.FC<TitleCardProps> = ({
  title,
  subtitle,
  accentColor,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isVertical = height > width;

  const progress = spring({
    frame,
    fps,
    config: {
      damping: 14,
      stiffness: 110,
    },
  });

  const scale = interpolate(progress, [0, 1], [0.85, 1]);
  const opacity = interpolate(progress, [0, 1], [0, 1]);
  const translateY = interpolate(progress, [0, 1], [60, 0]);

  return (
    <AbsoluteFill
      style={{
        background: "linear-gradient(135deg, #11111b 0%, #1e1e2e 100%)",
        justifyContent: "center",
        alignItems: "center",
        padding: isVertical ? "80px 64px" : "80px 120px",
        fontFamily: "Helvetica, Arial, sans-serif",
      }}
    >
      <div
        style={{
          transform: `scale(${scale}) translateY(${translateY}px)`,
          opacity,
          textAlign: "center",
          maxWidth: "90%",
        }}
      >
        <div
          style={{
            width: 96,
            height: 8,
            borderRadius: 4,
            backgroundColor: accentColor,
            margin: "0 auto 32px auto",
          }}
        />
        <h1
          style={{
            fontSize: isVertical ? 84 : 96,
            lineHeight: 1.1,
            color: "#ffffff",
            margin: "0 0 24px 0",
            fontWeight: 800,
          }}
        >
          {title}
        </h1>
        <p
          style={{
            fontSize: isVertical ? 36 : 40,
            color: accentColor,
            margin: 0,
            fontWeight: 500,
          }}
        >
          {subtitle}
        </p>
      </div>
    </AbsoluteFill>
  );
};
