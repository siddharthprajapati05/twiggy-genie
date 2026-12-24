import React from "react";
export function Bowl({ mini = false }: { mini?: boolean }) {
  return (
    <svg viewBox="0 0 340 270" aria-hidden className={mini ? "mini" : "art"}>
      <ellipse
        cx="174"
        cy="239"
        rx="104"
        ry="11"
        fill="#ba5d23"
        opacity=".14"
      />
      <g
        stroke="#222e23"
        strokeWidth="3"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <g fill="#fff9de">
          <path d="M55 62Q55 82 36 83Q55 84 55 104Q57 84 75 83Q57 82 55 62Z" />
          <path d="M288 122Q288 136 273 136Q288 138 288 151Q291 138 305 136Q290 134 288 122Z" />
        </g>
        <path
          d="M91 46l-6-13m22 11 2-17M75 56 60 49M281 181l17 6m-24 8 13 12"
          fill="none"
        />
        <g transform="rotate(-6 170 160)">
          <path
            d="M89 134C51 122 65 86 85 93C85 58 116 68 119 86C133 73 151 83 146 108L129 144"
            fill="#7faa42"
          />
          <path
            d="M80 105l38 32-12-44m-6 28-15 1M112 115l13-17"
            strokeWidth="2"
            fill="none"
          />
          <path
            d="M173 129L282 32q5-4 8 3l-1 4-110 94zm10 4L304 63q7-2 8 6l-1 2-124 67z"
            fill="#db653c"
          />
          <path
            fill="#f7ae27"
            d="M104 138C92 105 116 87 137 88C141 62 179 49 203 86Q239 93 238 144z"
          />
          {Array.from({ length: 6 }, (_, i) => (
            <path
              key={i}
              d={
                "M" +
                (105 + i * 9) +
                " 135q-6 -34 20 -35c24 0 34 -57 66 -11q9 12 15 43"
              }
              fill="none"
              stroke="#864218"
              strokeWidth="2.6"
              transform={"translate(0 " + (i * 4 - 3) + ")"}
            />
          ))}
          <path
            d="M194 142C175 121 191 107 203 102C222 85 255 94 261 121Q272 152 221 158Z"
            fill="#fff9e4"
          />
          <circle cx="228" cy="124" r="19" fill="#fdbb25" />
          <path
            d="M216 121q3-10 13-9"
            stroke="#fff5d2"
            fill="none"
            strokeWidth="4"
          />
          <path
            d="M112 142q-20-23 20-19q23 4 42-31q1 51-62 50"
            fill="#dd4b28"
          />
          <path
            d="M174 95q7-6 5-14"
            fill="none"
            stroke="#467333"
            strokeWidth="6"
          />
          <path
            d="M120 217Q120 240 137 241H200Q215 239 215 212"
            fill="#217253"
          />
          <path
            d="M54 136C64 205 107 228 168 228C224 228 268 202 276 136Z"
            fill="#fff3ca"
          />
          <path
            d="M65 167Q101 229 208 223Q258 212 271 153Q228 189 65 167"
            fill="#ffd98a"
            stroke="none"
          />
          <rect x="51" y="132" width="228" height="15" rx="7" fill="#fff8d8" />
          <path
            d="M90 186q14 20 39 25"
            fill="none"
            stroke="#fff5d8"
            strokeWidth="6"
          />
          <ellipse cx="141" cy="177" rx="4" ry="8" fill="#222e23" />
          <ellipse cx="193" cy="177" rx="4" ry="8" fill="#222e23" />
          <path d="M157 187Q167 201 177 187" fill="none" strokeWidth="4" />
          <g fill="#f88766" stroke="none">
            <ellipse cx="124" cy="187" rx="10" ry="5" />
            <ellipse cx="211" cy="187" rx="10" ry="5" />
          </g>
        </g>
      </g>
    </svg>
  );
}
