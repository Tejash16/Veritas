import { describe, expect, it } from 'vitest';

import { createLru } from './lruCache';

describe('createLru', () => {
  it('evicts the least recently used key past capacity', () => {
    const lru = createLru(60);
    for (let i = 0; i < 60; i++) lru.set(`k${i}`, i);
    expect(lru.size).toBe(60);

    lru.set('k60', 60); // 61st insert
    expect(lru.size).toBe(60);
    expect(lru.has('k0')).toBe(false); // oldest gone
    expect(lru.has('k1')).toBe(true);
  });

  it('get refreshes recency', () => {
    const lru = createLru(2);
    lru.set('a', 1);
    lru.set('b', 2);
    expect(lru.get('a')).toBe(1); // a is now most recent
    lru.set('c', 3);              // evicts b, not a
    expect(lru.has('a')).toBe(true);
    expect(lru.has('b')).toBe(false);
    expect(lru.get('missing')).toBeUndefined();
  });

  it('set on an existing key updates value and recency without evicting', () => {
    const lru = createLru(2);
    lru.set('a', 1);
    lru.set('b', 2);
    lru.set('a', 10); // refresh, no growth
    expect(lru.size).toBe(2);
    lru.set('c', 3);  // evicts b
    expect(lru.get('a')).toBe(10);
    expect(lru.has('b')).toBe(false);
  });

  it('delete and clear', () => {
    const lru = createLru(4);
    lru.set('a', 1);
    lru.set('b', 2);
    expect(lru.delete('a')).toBe(true);
    expect(lru.has('a')).toBe(false);
    lru.clear();
    expect(lru.size).toBe(0);
  });
});
