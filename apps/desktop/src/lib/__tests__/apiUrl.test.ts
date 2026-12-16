import { describe, expect, it } from 'vitest';
import { resolveApiUrl } from '../../api/client';

describe('resolveApiUrl', () => {
  it('explicit env URL wins and trailing slash is trimmed', () => {
    expect(resolveApiUrl('https://rms.example.ma/', '192.168.1.5')).toBe('https://rms.example.ma');
  });
  it('phone on LAN IP calls the PC backend on the same IP', () => {
    expect(resolveApiUrl(undefined, '192.168.1.5')).toBe('http://192.168.1.5:8000');
  });
  it('desktop loopback stays loopback', () => {
    expect(resolveApiUrl(undefined, '127.0.0.1')).toBe('http://127.0.0.1:8000');
    expect(resolveApiUrl(undefined, 'localhost')).toBe('http://localhost:8000');
  });
  it('no hostname (Electron file://) falls back to 127.0.0.1', () => {
    expect(resolveApiUrl(undefined, '')).toBe('http://127.0.0.1:8000');
    expect(resolveApiUrl(undefined, undefined)).toBe('http://127.0.0.1:8000');
  });
});
