import { describe, expect, it } from 'vitest';
import { nextBackoffMs, queryKeysForEvent, websocketUrl } from '../realtime';

describe('realtime event mapping', () => {
  it('order events refresh orders/dashboard', () => {
    expect(queryKeysForEvent('order.created')).toContainEqual(['orders']);
    expect(queryKeysForEvent('order.status_changed')).toContainEqual(['orders']);
    expect(queryKeysForEvent('order.payment')).toContainEqual(['cash']);
  });

  it('notification and backup events refresh their screens', () => {
    expect(queryKeysForEvent('notification.created')).toEqual([['notifications']]);
    expect(queryKeysForEvent('backup.created')).toContainEqual(['backups']);
    expect(queryKeysForEvent('inventory.changed')).toContainEqual(['ingredients']);
  });

  it('unknown events invalidate nothing', () => {
    expect(queryKeysForEvent('something.else')).toEqual([]);
  });
});

describe('reconnect backoff', () => {
  it('doubles from 1s and caps at 30s', () => {
    expect(nextBackoffMs(0)).toBe(1000);
    expect(nextBackoffMs(1)).toBe(2000);
    expect(nextBackoffMs(3)).toBe(8000);
    expect(nextBackoffMs(20)).toBe(30_000);
  });
});

describe('websocket url', () => {
  it('converts http/https API urls', () => {
    expect(websocketUrl('http://127.0.0.1:8000')).toBe('ws://127.0.0.1:8000/ws/events');
    expect(websocketUrl('https://rms.example.ma')).toBe('wss://rms.example.ma/ws/events');
    expect(websocketUrl('', 'https://abc.trycloudflare.com')).toBe('wss://abc.trycloudflare.com/ws/events');
    expect(websocketUrl('', 'http://192.168.1.5:5173')).toBe('ws://192.168.1.5:5173/ws/events');
  });
});
