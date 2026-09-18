"use client";

import { useEffect, useState } from "react";

interface TypingStreamProps {
  text: string;
  speed?: number;
  onComplete?: () => void;
}

export function TypingStream({ text, speed = 20, onComplete }: TypingStreamProps) {
  const [displayed, setDisplayed] = useState("");
  const [showCursor, setShowCursor] = useState(true);

  useEffect(() => {
    if (displayed.length >= text.length) {
      if (onComplete) {
        const timer = setTimeout(onComplete, 100);
        return () => clearTimeout(timer);
      }
      return;
    }

    const timer = setTimeout(() => {
      setDisplayed(text.slice(0, displayed.length + 1));
    }, speed);

    return () => clearTimeout(timer);
  }, [displayed, text, speed, onComplete]);

  return (
    <span>
      {displayed}
      <span className="animate-typing-cursor text-flow-navy-4">|</span>
    </span>
  );
}