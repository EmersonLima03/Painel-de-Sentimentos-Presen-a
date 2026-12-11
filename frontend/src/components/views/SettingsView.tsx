import { useState } from "react";
import { PageHeader } from "../layout/PageHeader";
import { SectionHeader } from "../ui/SectionHeader";
import { loadAulaMeta, saveAulaMeta, type AulaMeta } from "../../utils/aulaMeta";
import { CloudAuthPanel } from "../../cloud/CloudAuthPanel";

type Props = {
  status: any;
  qaEnabled: boolean;
};

export function SettingsView({ status, qaEnabled }: Props) {
  const [token, setToken] = useState(() => localStorage.getItem("api_token") || "");
  const [saved, setSaved] = useState(false);
  const [aula, setAula] = useState<AulaMeta>(() => loadAulaMeta());
  const [aulaSaved, setAulaSaved] = useState(false);
  const [durationMode, setDurationMode] = useState<"50" | "100" | "custom">(() => {
    const m = loadAulaMeta().durationMinutes;
    if (m === 50) return "50";
    if (m === 100) return "100";
    return "custom";
  });

  const save = () => {
    localStorage.setItem("api_token", token.trim());
    setSaved(true);
    setTimeout(() => setSaved(false), 2000);
  };

  const saveAula = () => {
    const minutes =
      durationMode === "50" ? 50 : durationMode === "100" ? 100 : aula.durationMinutes || 50;
    const next = { ...aula, durationMinutes: minutes };
    saveAulaMeta(next);
    setAula(next);
    window.dispatchEvent(new Event("presenca-aula-meta"));
    setAulaSaved(true);
    setTimeout(() => setAulaSaved(false), 2000);
  };

  return (
    <section className="settings-view">
      <PageHeader
        title="Configurações"
        subtitle="Conta e preferências deste navegador"
        hideDisclaimer
      />

      <div className="panel">
        <SectionHeader title="Conta" subtitle="Login na plataforma Sentimentos" />
        <CloudAuthPanel />
      </div>

      <div className="panel">
        <SectionHeader
          title="Como iniciar uma aula"
          subtitle="Use Administração → Aulas (gestor) ou Minhas aulas (professor)"
        />
        <p className="muted settings-note">
          O cabeçalho da tela Ao vivo mostra a aula iniciada no painel. Não é preciso preencher
          turma/disciplina aqui.
        </p>
      </div>

      <details className="panel settings-advanced">
        <summary>
          <strong>Avançado</strong>
          <span className="muted"> — token, modo e ferramentas técnicas</span>
        </summary>

        <div className="settings-advanced-body">
          <SectionHeader title="Espelho local (opcional)" />
          <p className="muted settings-note">
            Não substitui a aula iniciada em Administração. Só um atalho visual legado.
          </p>
          <label className="settings-field">
            <span>Turma</span>
            <input
              type="text"
              value={aula.turma}
              onChange={(e) => setAula({ ...aula, turma: e.target.value })}
              placeholder="Ex.: 8º Ano B"
              autoComplete="off"
            />
          </label>
          <label className="settings-field">
            <span>Disciplina</span>
            <input
              type="text"
              value={aula.disciplina}
              onChange={(e) => setAula({ ...aula, disciplina: e.target.value })}
              placeholder="Ex.: Matemática"
              autoComplete="off"
            />
          </label>
          <label className="settings-field">
            <span>Professor</span>
            <input
              type="text"
              value={aula.professor}
              onChange={(e) => setAula({ ...aula, professor: e.target.value })}
              placeholder="Ex.: Marcos Silva"
              autoComplete="off"
            />
          </label>
          <fieldset className="settings-fieldset">
            <legend>Duração prevista</legend>
            <label className="settings-radio">
              <input
                type="radio"
                name="dur"
                checked={durationMode === "50"}
                onChange={() => setDurationMode("50")}
              />
              50 min
            </label>
            <label className="settings-radio">
              <input
                type="radio"
                name="dur"
                checked={durationMode === "100"}
                onChange={() => setDurationMode("100")}
              />
              100 min
            </label>
            <label className="settings-radio">
              <input
                type="radio"
                name="dur"
                checked={durationMode === "custom"}
                onChange={() => setDurationMode("custom")}
              />
              Personalizada
            </label>
            {durationMode === "custom" && (
              <label className="settings-field">
                <span>Minutos</span>
                <input
                  type="number"
                  min={1}
                  max={300}
                  value={aula.durationMinutes ?? 50}
                  onChange={(e) =>
                    setAula({ ...aula, durationMinutes: Math.max(1, Number(e.target.value) || 50) })
                  }
                />
              </label>
            )}
          </fieldset>
          <button type="button" className="btn primary" onClick={saveAula}>
            Salvar espelho local
          </button>
          {aulaSaved && <span className="muted"> Salvo.</span>}

          <SectionHeader title="Token da API" />
          <label className="settings-field">
            <span>Token de acesso (opcional)</span>
            <input
              type="password"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="Opcional"
              autoComplete="off"
            />
          </label>
          <button type="button" className="btn primary" onClick={save}>
            Salvar token
          </button>
          {saved && <span className="muted"> Salvo.</span>}

          <SectionHeader title="Sessão" />
          <p>
            Modo atual: <strong>{status?.runtime_mode || "—"}</strong>
          </p>
          <p className="muted">
            Controles de demonstração aparecem em Ao vivo quando o modo for demo.
          </p>

          <SectionHeader title="Ferramentas técnicas" />
          <ul className="settings-links">
            <li>
              <a href="/dashboard-legacy">Painel legado</a>
            </li>
            <li>
              <a href="/debug/vision" target="_blank" rel="noreferrer">
                Visão técnica da câmera
              </a>
            </li>
            <li>
              {qaEnabled ? (
                <span>Ferramentas internas ativas</span>
              ) : (
                <a href="?qa=1">Ativar ferramentas internas</a>
              )}
            </li>
          </ul>
        </div>
      </details>
    </section>
  );
}
