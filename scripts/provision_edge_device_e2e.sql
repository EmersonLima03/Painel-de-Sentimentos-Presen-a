-- Provisionamento Edge → Supabase A (Escola E2E Real)
-- Token: DEVICE_TOKEN do .env (hash SHA-256 abaixo; sem plaintext)
-- School: aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa1
-- Room: Lab 7.0

INSERT INTO public.edge_devices (
  id, organization_id, school_id, room_id, device_code, display_name, status
) VALUES (
  '4e4f3854-d6fc-452e-8a24-eaec74594875',
  '11111111-1111-1111-1111-111111111111',
  'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa1',
  '0e4ce297-56a8-4539-87cf-fe7240c2648f',
  'edge-demo-001',
  'Edge Demo Lab 7.0',
  'offline'
)
ON CONFLICT (device_code) DO UPDATE SET
  display_name = EXCLUDED.display_name,
  room_id = EXCLUDED.room_id,
  school_id = EXCLUDED.school_id,
  organization_id = EXCLUDED.organization_id;

INSERT INTO public.device_credentials (edge_device_id, token_hash, label)
SELECT d.id, 'f46d8e498eb37afd6b9ceecfd56481943bb479b88ba8de9424747076cd413f0f', 'edge-demo-e2e'
FROM public.edge_devices d
WHERE d.device_code = 'edge-demo-001'
  AND NOT EXISTS (
    SELECT 1 FROM public.device_credentials c
    WHERE c.edge_device_id = d.id
      AND c.token_hash = 'f46d8e498eb37afd6b9ceecfd56481943bb479b88ba8de9424747076cd413f0f'
      AND c.revoked_at IS NULL
  );
