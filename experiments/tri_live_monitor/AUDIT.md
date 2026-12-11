# TRI Live Monitor — auditoria do endpoint (read-only)

Data da auditoria: 2026-09-10  
Fonte: código `app/api/v1.py` + `publish_live_debug` + `docs/DEBUG_VISION_UI_HANDOFF.md`  
Probe ao vivo neste momento: **endpoint indisponível** (app não estava em `:8000`).

## Endpoint

`GET /api/v1/live/debug-snapshot`  
Auth: `require_api_token` (aberto se `API_AUTH_TOKEN` vazio; senão `X-API-Token` / `?api_token=`)  
Restrição: localhost (salvo `debug_vision_allow_remote`)  
Método do monitor: **somente GET** (proxy read-only).

## Campos de raiz (esperados)

| Campo | Presente (contrato/código) |
|-------|----------------------------|
| `updated_at` | SIM (timestamp unix) |
| `camera_id` | SIM |
| `tracks` | SIM (lista — **múltiplos tracks** se o pipeline publicar vários) |
| `bindings` | SIM (hoje costuma `[]`) |
| `live_event_buffer` | SIM |
| `data_freshness_meta` | SIM |
| `phones` / `signals` | SIM (overlay) |
| `visible_people` / `recognized_people` / … | SIM (agregados) |
| `observation_quality` / `latencies_ms` / `module_modes` | SIM |
| `security` / `runtime_mode` / `is_simulated` | SIM (`_enrich`) |

## Por track — o que o monitor pode mostrar

| Pedido do monitor | No payload? | Onde ler |
|-------------------|-------------|----------|
| track_id | SIM | `track_id` / `person_track_id` |
| student_id | SIM | top-level e/ou `identity.student_id` |
| identity_state | SIM | `identity.identity_state` |
| full_name | SIM | top-level / `identity.full_name` |
| confidence (identidade) | SIM | `identity.confidence` / `identity_confidence` / `confidence` |
| face_confirmed (bool dedicado) | **NÃO** | usar `identity_state == "face_confirmed"` → display; senão N/A |
| tracking state | SIM | `tracking_state` / `observability.tracking_state` |
| phone | SIM | `phone.state` ou `phone.status` |
| pose | SIM | `head_state.state` (não há campo `pose.state` obrigatório no handoff; `pose` opcional) |
| pose confidence | SE existir | `head_state.confidence` |
| emotion | SIM | `expression.smoothed_state` / `normalized_state` / `confidence` / `provider` |
| drowsiness | SIM | `drowsiness.state` |
| occlusion | SIM | `face_occlusion.state` |
| attention | SIM | `visual_attention.state` |
| presence (estado por track) | **NÃO dedicado** | agregados na raiz (`recognized_people` etc.) → card mostra **N/A** + opcionalmente agregados |
| timestamps | SIM | `updated_at` na raiz; identidade pode ter `last_face_confirmation_at` etc. |

## Multi-track

O endpoint retorna **`tracks: []`** — zero, um ou vários.  
O monitor renderiza **um card por elemento** de `tracks`, sem misturar.

## Limitação documentada

Se só houver 1 track na sala (caso típico home office), a UI mostrará 1 card — isso é o payload, não bug do monitor.
