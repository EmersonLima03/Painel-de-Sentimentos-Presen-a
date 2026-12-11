import type { Tab } from "../../types";
import {
  Radio,
  FileBarChart2,
  School,
  History,
  FlaskConical,
  Settings,
  Shield,
  ExternalLink,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

type NavItem = {
  id: Tab;
  label: string;
  badge?: number;
};

type Props = {
  active: Tab;
  onNavigate: (tab: Tab) => void;
  productItems: NavItem[];
  adminItems?: NavItem[];
  qaItems?: NavItem[];
  open?: boolean;
  onClose?: () => void;
};

const ICONS: Partial<Record<Tab, LucideIcon>> = {
  live: Radio,
  overview: Radio,
  report: FileBarChart2,
  school: School,
  history: History,
  lxpHomolog: FlaskConical,
  settings: Settings,
  admin: Shield,
};

export function AppSidebar({
  active,
  onNavigate,
  productItems,
  adminItems = [],
  qaItems = [],
  open,
  onClose,
}: Props) {
  const go = (id: Tab) => {
    onNavigate(id);
    onClose?.();
  };

  const renderItem = (item: NavItem) => {
    const Icon = ICONS[item.id];
    const isActive =
      active === item.id || (item.id === "live" && active === "overview");
    return (
      <button
        key={item.id}
        type="button"
        className={`sidebar-item ${isActive ? "active" : ""}`}
        onClick={() => go(item.id)}
        aria-current={isActive ? "page" : undefined}
      >
        <span className="sidebar-item-main">
          {Icon ? <Icon size={16} strokeWidth={1.75} aria-hidden /> : null}
          <span>{item.label}</span>
        </span>
        {item.badge != null && item.badge > 0 && (
          <span className="tab-badge">{item.badge}</span>
        )}
      </button>
    );
  };

  return (
    <>
      {open && <div className="sidebar-backdrop" onClick={onClose} aria-hidden />}
      <aside className={`app-sidebar ${open ? "open" : ""}`} aria-label="Navegação principal">
        <div className="sidebar-brand">
          <div className="sidebar-brand-mark" aria-hidden>
            <Radio size={18} strokeWidth={2} />
          </div>
          <div>
            <strong>Presença</strong>
            <span className="muted">painel da aula</span>
          </div>
        </div>
        <nav className="sidebar-nav">{productItems.map(renderItem)}</nav>
        {adminItems.length > 0 && (
          <div className="sidebar-qa">
            <div className="sidebar-section-label">Administração</div>
            {adminItems.map(renderItem)}
          </div>
        )}
        {qaItems.length > 0 && (
          <div className="sidebar-qa">
            <div className="sidebar-section-label">Ferramentas internas</div>
            {qaItems.map(renderItem)}
          </div>
        )}
        <div className="sidebar-foot muted">
          <a href="/dashboard-legacy" className="sidebar-link">
            Painel legado
            <ExternalLink size={12} aria-hidden />
          </a>
          <span className="sidebar-version">Sentimentos v0.1.0</span>
        </div>
      </aside>
    </>
  );
}
