# Seed — Escola Piloto MVP (opção A)

**Data:** 2026-09-18  
**Ação:** INSERT somente — **nenhum** dado Demo/Escola B/E2E foi apagado.

| Entidade | ID | Nota |
|----------|-----|------|
| school | `44444444-4444-4444-4444-444444444444` | Escola Piloto MVP |
| subject | `…401` | Matematica |
| class_group | `…402` | 8o Ano Piloto |
| room | `…403` | Sala Piloto 01 |
| students | `…411/412/413` | Homolog p01/p02/p03 |
| lesson_occurrence | `…421` | external_lesson_id=`lesson-8b-math-50` |
| camera | `…431` | Cam USB Piloto (`edge_camera_id=usb-piloto-01`) |

### Mapa explícito (homologação — não inventado)

| cloud full_name | edge_student_key | external_ref (Simulator) |
|-----------------|------------------|--------------------------|
| Homolog Edge p01 | p01 | ext-stu-001 |
| Homolog Edge p02 | p02 | ext-stu-002 |
| Homolog Edge p03 | p03 | ext-stu-003 |

Memberships: gestor.demo + professor.demo também na escola piloto (além da Demo).

### Não removido (lab preservado)

- Escola Demo Sentimentos (`2222…`)
- Escola B Isolamento (`3333…`)
- Alunos Smoke/E2E/CRUD
- 7 class_sessions `active` órfãs no tenant Demo (não encerradas automaticamente)

### Edge device rebind (2026-09-18)

Device `edge-demo-001` (id `4e4f3854-...`) foi **reatribuido** da Escola Demo para Escola Piloto MVP para eliminar `school_mismatch` no ingest.
Nao houve delete. Demo fica sem device nesta maquina ate rebind inverso.
