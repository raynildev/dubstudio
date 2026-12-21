import test from 'node:test'
import assert from 'node:assert/strict'
import { gib, check } from '../src/status.ts'

test('unknown is distinct from zero', () => {
  assert.equal(gib(null), '—')
  assert.equal(gib(0), '0.0 GiB')
  assert.equal(gib(1.5 * 2 ** 30), '1.5 GiB')
})
test('failed or unrelated services cannot appear healthy', async t => {
  const mock = t.mock.method(globalThis, 'fetch', async () => new Response('', { status: 503 }))
  await assert.rejects(check(new AbortController().signal), /failed/)
  mock.mock.mockImplementation(async () => Response.json({status:'ok'}))
  await assert.rejects(check(new AbortController().signal), /Unexpected/)
})

test('missing codecs do not prevent a valid CPU profile', async t => {
  const data = {
    os: 'Linux', arch: 'x86_64', logical_cpus: 4, profile: 'cpu',
    cuda_devices: null, memory_bytes: {total:null, available:null},
    disk_bytes: {total:1, free:0}, tools: {ffmpeg:null, ffprobe:null}
  }
  t.mock.method(globalThis, 'fetch', async url => Response.json(
    url === '/health' ? {service:'dubstudio', stage:'A0', status:'ok'} : data
  ))
  assert.deepEqual(await check(new AbortController().signal), data)
})
