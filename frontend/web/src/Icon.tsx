const paths = {
  new: "M12 5v14M5 12h14",
  history: "M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v5l3 2",
  watch: "M5 4a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v17l-7-5-7 5z",
  calendar:
    "M4 5h16a1 1 0 0 1 1 1v14H3V6a1 1 0 0 1 1-1M7 3v4m10-4v4M3 10h18M7 14h1m4 0h1m4 0h.1M7 17h1m4 0h1",
  compare: "M3 7h17l-4-4m5 14H4l4 4M20 7l-4 4M4 17l4-4",
  portfolio: "M10 3a9 9 0 1 0 11 11H10zM14 2v8h8a9 9 0 0 0-8-8z",
  settings:
    "M9 4l1-2h4l1 2 2 1 2-.1 2 3.5-1 2v3l1 2-2 3.5-2-.1-2 1-1 2h-4l-1-2-2-1-2 .1-2-3.5 1-2v-3l-1-2 2-3.5 2 .1zM15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0",
  docs: "M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14",
  menu: "M3 6h18M3 12h18M3 18h18",
  close: "M5 5l14 14M5 19L19 5",
  panel: "M3 4h18v16H3zM9 4v16",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0m-2 5 6 6",
  setup:
    "M3 7h4m4 0h10M3 17h10m4 0h4M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  layers: "M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5",
  bars: "M4 20v-7m5 7V5m6 15V9m5 11V3",
  trend: "M2 17l7-7 4 4 8-9m-7 0h7v7",
  file: "M5 3h10l4 4v14H5zM14 3v5h5M9 12h6m-6 4h6",
  news: "M5 5h16v14a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V9h3m0-4v14q0 2-1 2M9 9h4v4H9zM16 9h2m-2 4h2m-9 4h9",
  shield: "M12 2q5 3 9 3c0 9-3 14-9 17C6 19 3 14 3 5q4 0 9-3zm-4 10 3 3 5-6",
  chat: "M3 4h18v13H9l-6 4zM7 9h10M7 13h6",
};
export function Icon({ name }: { name: keyof typeof paths }) {
  return (
    <svg
      className="icon"
      width="20"
      height="20"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.65"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={paths[name]} />
    </svg>
  );
}
