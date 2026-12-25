"use client";

import React from "react";

function renderInlineFormatting(text: string, darkMode: boolean): React.ReactNode[] {
  const tokens = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g);
  return tokens.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong
          key={idx}
          className={darkMode ? "font-bold text-white" : "font-bold text-slate-900"}
        >
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code
          key={idx}
          className={
            darkMode
              ? "px-1.5 py-0.5 rounded bg-slate-950/70 text-teal-300 font-mono text-[11px]"
              : "px-1.5 py-0.5 rounded bg-slate-200/80 text-sky-900 font-mono text-[11px]"
          }
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith("*") && part.endsWith("*") && part.length > 2) {
      return (
        <em key={idx} className="italic opacity-90">
          {part.slice(1, -1)}
        </em>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

export default function AIMarkdownContent({
  content,
  darkMode = true,
}: {
  content: string;
  darkMode?: boolean;
}) {
  const lines = content.split(/\r?\n/);

  return (
    <div className="space-y-1.5 leading-relaxed">
      {lines.map((rawLine, index) => {
        const line = rawLine.trimEnd();
        const trimmed = line.trim();

        if (!trimmed) {
          return <div key={index} className="h-1" />;
        }

        if (trimmed === "---" || trimmed === "***") {
          return (
            <hr
              key={index}
              className={darkMode ? "my-2 border-white/15" : "my-2 border-slate-200"}
            />
          );
        }

        if (trimmed.startsWith("#### ")) {
          return (
            <h4
              key={index}
              className={`pt-1.5 text-xs sm:text-sm font-extrabold ${
                darkMode ? "text-cyan-300" : "text-sky-900"
              }`}
            >
              {renderInlineFormatting(trimmed.slice(5), darkMode)}
            </h4>
          );
        }

        if (trimmed.startsWith("### ")) {
          const headingText = trimmed.slice(4);
          const isKeyPoints = headingText.toLowerCase().includes("key points in english");
          return (
            <h3
              key={index}
              className={`pt-1.5 text-xs sm:text-sm font-black uppercase tracking-wide ${
                isKeyPoints
                  ? darkMode
                    ? "text-amber-300"
                    : "text-amber-800"
                  : darkMode
                  ? "text-teal-300"
                  : "text-teal-800"
              }`}
            >
              {renderInlineFormatting(headingText, darkMode)}
            </h3>
          );
        }

        const bulletMatch = trimmed.match(/^[-•*]\s+(.+)$/);
        if (bulletMatch) {
          const indentLevel = line.search(/\S/);
          return (
            <div
              key={index}
              className={`flex items-start gap-2 ${indentLevel >= 2 ? "pl-4" : "pl-1"}`}
            >
              <span className={darkMode ? "text-teal-400 mt-0.5" : "text-teal-600 mt-0.5"}>
                •
              </span>
              <span className="flex-1">{renderInlineFormatting(bulletMatch[1], darkMode)}</span>
            </div>
          );
        }

        const numberedMatch = trimmed.match(/^(\d+\.)\s+(.+)$/);
        if (numberedMatch) {
          return (
            <div key={index} className="flex items-start gap-2 pl-1">
              <span
                className={`font-bold shrink-0 ${
                  darkMode ? "text-teal-300" : "text-sky-700"
                }`}
              >
                {numberedMatch[1]}
              </span>
              <span className="flex-1">
                {renderInlineFormatting(numberedMatch[2], darkMode)}
              </span>
            </div>
          );
        }

        return <p key={index}>{renderInlineFormatting(trimmed, darkMode)}</p>;
      })}
    </div>
  );
}
