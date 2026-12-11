async (page) => {
  // Credenciais lidas via fs sync — sem dynamic import (compatível com MCP VM).
  const fs = require("node:fs");
  const path = require("node:path");
  const envPath = path.join(
    "c:",
    "Users",
    "dulin",
    "OneDrive",
    "Documentos",
    "Teste de monitoramento",
    "Presenca",
    ".env.smoke.local",
  );
  const env = {};
  for (const line of fs.readFileSync(envPath, "utf8").split(/\r?\n/)) {
    if (!line || line.startsWith("#") || !line.includes("=")) continue;
    const i = line.indexOf("=");
    env[line.slice(0, i)] = line.slice(i + 1);
  }
  const base =
    "c:/Users/dulin/OneDrive/Documentos/Teste de monitoramento/Presenca/experiments/smoke_e2e_sentimentos/e2e_validation/ui";
  const shot = async (name) => {
    await page.screenshot({ path: `${base}/${name}.png`, fullPage: true });
    return name;
  };
  const results = [];

  async function login(email, password, label) {
    await page.goto("http://127.0.0.1:4173/");
    await page.waitForTimeout(700);
    await page.getByRole("button", { name: "Configurações" }).click();
    await page.waitForTimeout(400);
    const sair = page.getByRole("button", { name: /Sair|Logout/i });
    if ((await sair.count()) > 0) {
      await sair.first().click();
      await page.waitForTimeout(900);
      await page.getByRole("button", { name: "Configurações" }).click();
      await page.waitForTimeout(400);
    }
    await page.getByLabel("E-mail").fill(email);
    await page.getByLabel("Senha").fill(password);
    await page.getByRole("button", { name: "Entrar" }).click();
    await page.waitForTimeout(3500);
    const body = await page.locator("body").innerText();
    const adminCount = await page.getByRole("button", { name: /Administra/i }).count();
    const nav = {};
    for (const name of [
      "Ao vivo",
      "Relatórios",
      "Escola",
      "Histórico",
      "Configurações",
      "Administração",
      "Minhas turmas",
    ]) {
      nav[name] = await page.getByRole("button", { name: new RegExp(name, "i") }).count();
    }
    await shot(`flow_${label}_home`);
    results.push({ role: label, adminCount, nav, snippet: body.slice(0, 300) });
    return { adminCount, body };
  }

  // --- GESTOR ---
  await login(env.SMOKE_GESTOR_EMAIL, env.SMOKE_GESTOR_PASSWORD, "gestor");
  const admin = page.getByRole("button", { name: /Administra/i });
  if ((await admin.count()) > 0) {
    await admin.first().click();
    await page.waitForTimeout(1000);
    await shot("flow_gestor_admin");
    for (const tab of [
      "Escola",
      "Equipe",
      "Disciplinas",
      "Turmas",
      "Alunos",
      "Matrículas",
      "Salas",
      "Devices",
      "Câmeras",
      "Professores",
    ]) {
      const b = page.getByRole("button", { name: new RegExp(tab, "i") });
      if ((await b.count()) > 0) {
        await b.first().click();
        await page.waitForTimeout(700);
        await shot(`flow_gestor_${tab}`);
        results.push({
          tab,
          ok: true,
          text: (await page.locator("body").innerText()).slice(0, 160),
        });
      } else {
        results.push({ tab, ok: false });
      }
    }
    // CRUD disciplina + reload
    const discTab = page.getByRole("button", { name: /Disciplina/i });
    if ((await discTab.count()) > 0) {
      await discTab.first().click();
      await page.waitForTimeout(500);
      const nome = page.getByLabel(/Nome/i);
      if ((await nome.count()) > 0) {
        const n = `UI Disc ${Date.now().toString().slice(-5)}`;
        await nome.first().fill(n);
        const add = page.getByRole("button", { name: /Adicionar|Criar|Salvar/i });
        if ((await add.count()) > 0) {
          await add.first().click();
          await page.waitForTimeout(1400);
        }
        await page.reload();
        await page.waitForTimeout(1400);
        if ((await admin.count()) > 0) await admin.first().click();
        if ((await discTab.count()) > 0) await discTab.first().click();
        const body = await page.locator("body").innerText();
        results.push({ crud: "disciplina", name: n, persisted: body.includes(n) });
        await shot("flow_gestor_disc_persist");
      }
    }
  } else {
    results.push({ error: "gestor_sem_administracao" });
  }

  await page.getByRole("button", { name: /Hist/i }).first().click();
  await page.waitForTimeout(1000);
  await shot("flow_gestor_historico");
  results.push({ historico: (await page.locator("body").innerText()).slice(0, 250) });

  await page.getByRole("button", { name: /Ao vivo/i }).first().click();
  await page.waitForTimeout(1000);
  const live = (await page.locator("body").innerText()).toLowerCase();
  results.push({
    dashboard: {
      techLeak: /yolo|bytetrack|threshold|confidence/.test(live),
      hasPresentes: live.includes("presentes"),
      hasAtencao: live.includes("aten"),
    },
  });
  await shot("flow_gestor_aovivo");

  // --- PROFESSOR ---
  await login(env.SMOKE_PROFESSOR_EMAIL, env.SMOKE_PROFESSOR_PASSWORD, "professor");
  await page.goto("http://127.0.0.1:4173/?view=admin");
  await page.waitForTimeout(1200);
  const pBody = (await page.locator("body").innerText()).toLowerCase();
  results.push({
    professorAdminUrl: {
      exposed: pBody.includes("nova disciplina") || pBody.includes("convidar"),
      snippet: pBody.slice(0, 200),
    },
  });
  await shot("flow_professor_admin_url");

  // --- MONITOR ---
  await login(env.SMOKE_MONITOR_EMAIL, env.SMOKE_MONITOR_PASSWORD, "monitor");
  await page.goto("http://127.0.0.1:4173/?view=admin");
  await page.waitForTimeout(1200);
  const mBody = (await page.locator("body").innerText()).toLowerCase();
  results.push({
    monitorAdminUrl: {
      exposed: mBody.includes("nova disciplina") || mBody.includes("convidar"),
      snippet: mBody.slice(0, 200),
    },
  });
  await shot("flow_monitor_admin_url");

  return results;
}
