import {
  LuActivity,
  LuBot,
  LuBox,
  LuCalendarDays,
  LuCircleCheckBig,
  LuClapperboard,
  LuFilm,
  LuFolder,
  LuImage,
  LuImages,
  LuLanguages,
  LuLayoutDashboard,
  LuListChecks,
  LuMegaphone,
  LuMic,
  LuPenLine,
  LuScissors,
  LuSend,
  LuSettings,
  LuSlidersHorizontal,
  LuSquareSplitHorizontal,
  LuUsers,
  LuWorkflow,
} from "react-icons/lu";

/** Icon names used in routes.js. */
export const ICONS = {
  dashboard: LuLayoutDashboard,
  folder: LuFolder,
  images: LuImages,
  clapper: LuClapperboard,
  film: LuFilm,
  scissors: LuScissors,
  languages: LuLanguages,
  pen: LuPenLine,
  poster: LuImage,
  mic: LuMic,
  timeline: LuSquareSplitHorizontal,
  sliders: LuSlidersHorizontal,
  megaphone: LuMegaphone,
  bot: LuBot,
  workflow: LuWorkflow,
  check: LuCircleCheckBig,
  send: LuSend,
  calendar: LuCalendarDays,
  cube: LuBox,
  users: LuUsers,
  queue: LuListChecks,
  activity: LuActivity,
  settings: LuSettings,
};

/** Colour of each menu entry's app icon: a class in styles/glass.css. */
const TONES = {
  dashboard: "violet", projects: "blue", media: "teal", reels: "red", movies: "ink", long: "orange", translator: "indigo", script: "amber",
  poster: "pink", voices: "red", editor: "violet", sound: "ink", social: "blue", master: "indigo", autopilot: "teal", approvals: "green",
  publisher: "blue", calendar: "red", models: "violet", accounts: "green", jobs: "orange", monitor: "ink", settings: "gray",
};

/** A menu entry as a coloured app icon. */
export function AppIcon({ id, icon }) {
  const Icon = ICONS[icon];
  return <i className={`app-icon ${TONES[id] || "gray"}`} aria-hidden="true"><Icon /></i>;
}
