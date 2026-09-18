"use client";

import { MessageSquare, Sparkles, Zap } from "lucide-react";
import { ChatInterface } from "@/components/flow/ChatInterface";

export default function FlowPage() {
  return (
    <div className="min-h-screen">
      <div className="lg:w-64 lg:static" />
      <main className="lg:pl-64 min-h-screen">
        <div className="max-w-4xl mx-auto p-6 lg:p-8">
          {/* Header */}
          <header className="mb-8 animate-fade-in-up">
            <div className="flex items-center gap-3 mb-4">
              <div className="w-12 h-12 rounded-xl bg-gradient-navy flex items-center justify-center shadow-navy-glow">
                <MessageSquare className="w-6 h-6 text-white" />
              </div>
              <div>
                <h1 className="text-display-lg text-flow-text">FLOW</h1>
                <p className="text-label-md text-flow-muted mt-1">Chief of Staff AI</p>
              </div>
            </div>
            <p className="text-body-md text-flow-muted max-w-2xl">
              Ask me anything about your job search, applications, or career strategy.
            </p>
          </header>

          {/* Chat Container */}
          <div className="glass-card glass-card-hover rounded-2xl p-[22px] h-[calc(100vh-200px)] min-h-[500px]">
            <div className="h-full">
              <ChatInterface />
            </div>
          </div>

          {/* Status bar */}
          <div className="mt-4 flex items-center justify-between">
            <div className="flex items-center gap-3 text-sm text-flow-muted">
              <span className="flex items-center gap-1">
                <span className="w-2 h-2 rounded-full bg-flow-green animate-pulse-glow" />
                System Online
              </span>
              <span className="text-flow-border">|</span>
              <span>Powered by FLOW AI</span>
            </div>
            <div className="flex items-center gap-2 text-xs text-flow-muted">
              <Zap className="w-3 h-3 text-flow-navy-3" />
              <span>v2.1.0</span>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}