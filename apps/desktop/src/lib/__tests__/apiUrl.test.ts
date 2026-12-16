import { describe, expect, it } from 'vitest';
import { resolveApiUrl } from '../../api/client';

describe('resolveApiUrl', () => {
  it('explicit env URL wins and trailing slash is trimmed', () => {
    expect(resolveApiUrl('https://rms.example.ma/', '192.168.1.5')).toBe('https://rms.example.ma');
  });
  it('same-origin via Vite proxy: LAN, loopback and tunnel hostnames', () => {
    expect(resolveApiUrl(undefined, '192.168.1.5')).toBe('');
    expect(resolveApiUrl(undefined, '127.0.0.1')).toBe('');
    expect(resolveApiUrl(undefined, 'localhost')).toBe('');
    expect(resolveApiUrl(undefined, 'abc-def.trycloudflare.com')).toBe('');
  });
  it('no hostname (Electron file://) falls back to 127.0.0.1 backend', () => {
    expect(resolveApiUrl(undefined, '')).toBe('http://127.0.0.1:8000');
    expect(resolveApiUrl(undefined, undefined)).toBe('http://127.0.0.1:8000');
  });
});
