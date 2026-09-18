"use client";

import { Globe } from "lucide-react";
import { useState, useEffect } from "react";

export function GlobePackets() {
  const [packets, setPackets] = useState<Array<{ id: number; x: number; y: number; angle: number; opacity: number }>>(
    []
  );

  useEffect(() => {
    const createPacket = () => {
      setPackets((prev) => [
        ...prev,
        {
          id: Date.now() + Math.random(),
          x: 0,
          y: 0,
          angle: Math.random() * Math.PI * 2,
          opacity: 1,
        },
      ]);
    };

    const interval = setInterval(createPacket, 300);

    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    if (packets.length === 0) return;

    const updatePackets = () => {
      setPackets((prev) => {
        const updated = prev
          .map((packet) => ({
            ...packet,
            x: packet.x + Math.cos(packet.angle) * 2,
            y: packet.y + Math.sin(packet.angle) * 2,
            opacity: packet.opacity - 0.02,
          }))
          .filter((packet) => packet.opacity > 0);

        // Limit packets to prevent too many
        if (updated.length > 50) {
          return updated.slice(-50);
        }
        return updated;
      });
    };

    const animation = setInterval(updatePackets, 50);
    return () => clearInterval(animation);
  }, [packets]);

  return (
    <div className="relative w-[200px] h-[200px]">
      <div className="absolute inset-0">
        <Globe className="w-full h-full text-flow-navy-3/30" />
        <div className="absolute inset-0 rounded-full border border-flow-navy-3/20" />
        <div className="absolute inset-0 rounded-full border border-flow-navy-3/10 animate-globe-rotate" />
      </div>

      {/* Packets moving across globe */}
      <div className="absolute inset-0 pointer-events-none">
        {packets.map((packet) => (
          <div
            key={packet.id}
            className="absolute w-2 h-2 rounded-full bg-flow-navy-4/80"
            style={{
              left: `calc(50% + ${packet.x * 50}px)`,
              top: `calc(50% + ${packet.y * 50}px)`,
              opacity: packet.opacity,
              transform: `scale(${0.5 + packet.opacity * 0.5})`,
            }}
          />
        ))}
      </div>
    </div>
  );
}