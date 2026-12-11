# Correção Cloudflare — M2 apenas (HTTPS)

## Por que o Build #9c0ae14e falhou

Projeto Workers/Pages `painel-de-sentimentos-presen-a` tentou publicar **branch `main`** com:

- Build: `npm run dev` (errado — comando de desenvolvimento)
- Deploy: `npx wrangler deploy`
- Install: `pip install -r requirements.txt` do **produto inteiro** (torch==2.2.2)

Isso **não serve** para o M2. Workers/Pages **não rodam** FaceNet/YuNet/OpenCV.

## Arquitetura correta (M2 isolado)

```
Celular HTTPS
    → Cloudflare Tunnel (trycloudflare / domínio futuro)
        → PC local :8766
            → enrollment_gestor_server.py (branch feat/m2-enrollment-production)
```

**Não** publica `main`, TRI, M1, M3 nem `requirements.txt` do Edge.

## URLs ativas (sessão atual)

- Gestor: https://packing-gates-bernard-london.trycloudflare.com/gestor/
- Health: https://packing-gates-bernard-london.trycloudflare.com/healthz
- Aluno (exemplo campanha): ver share_link gerado no gestor

**Atenção:** URL `*.trycloudflare.com` é **temporária** (quick tunnel).
PC precisa permanecer ligado com `cloudflared` + M2 rodando.

## Produção estável (próximo passo)

1. Tunnel **nomeado** no dashboard Cloudflare + subdomínio isolado
2. `M2_PUBLIC_BASE_URL=https://enrollment.<seu-dominio>`
3. **Não** reconfigurar o Worker `painel-de-sentimentos-presen-a` para buildar `main` com torch
