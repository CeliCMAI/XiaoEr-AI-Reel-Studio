import { LuLayoutGrid } from "react-icons/lu";
import { useState } from "react";
import { useI18n } from "../i18n.jsx";
import { GROUPS, SECTIONS } from "../routes.js";
import { AppIcon } from "./icons.js";

/** Every tool of the studio as an app icon. Typing or a category narrows the grid; Enter opens the first match. */
export default function Launcher() {
  const { t } = useI18n();
  const [q, setQ] = useState("");
  const [group, setGroup] = useState("");
  const text = q.trim().toLowerCase();
  const apps = GROUPS.filter((g) => !group || g.id === group)
    .flatMap((g) => g.items)
    .filter((id) => id !== "dashboard" && (!text || [SECTIONS[id].label, ...SECTIONS[id].pages.map((p) => p[1])].some((k) => t(k).toLowerCase().includes(text))));
  const href = (id) => `#/${SECTIONS[id].pages[0][0]}`;
  return (
    <section className="launcher" aria-label={t("l_apps")}>
      <form
        className="launcher-find"
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
          if (text && apps.length) location.hash = href(apps[0]);
        }}
      >
        <LuLayoutGrid aria-hidden="true" />
        <input type="text" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("l_apps")} aria-label={t("l_find")} autoComplete="off" />
      </form>
      <div className="launcher-groups" role="group" aria-label={t("l_groups")}>
        {GROUPS.map((g) => (
          <button key={g.id} type="button" aria-pressed={group === g.id} onClick={() => setGroup(group === g.id ? "" : g.id)}>
            {t(g.id)}
          </button>
        ))}
      </div>
      {apps.length ? (
        <nav className="launcher-apps" aria-label={t("l_apps")}>
          {apps.map((id) => (
            <a key={id} href={href(id)}>
              <AppIcon id={id} icon={SECTIONS[id].icon} />
              <span>{t(SECTIONS[id].label)}</span>
            </a>
          ))}
        </nav>
      ) : (
        <p className="muted quiet" role="status">{t("s_no_results")}</p>
      )}
    </section>
  );
}
