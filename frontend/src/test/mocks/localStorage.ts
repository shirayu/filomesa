import { vi } from "vitest";

export const createMockLocalStorage = () => {
  const mockStorage: Record<string, string> = {};

  const clearMockStorage = () => {
    Object.keys(mockStorage).forEach((key) => {
      delete mockStorage[key];
    });
  };

  const mockLocalStorage = {
    getItem: vi.fn((key: string): string | null => mockStorage[key] ?? null),
    setItem: vi.fn((key: string, value: string) => {
      mockStorage[key] = value;
    }),
    removeItem: vi.fn((key: string) => {
      delete mockStorage[key];
    }),
    clear: vi.fn(() => {
      clearMockStorage();
    }),
  };

  return {
    mockStorage,
    mockLocalStorage,
    clearMockStorage,
  };
};

export type MockStorageHandle = ReturnType<typeof createMockLocalStorage>;
