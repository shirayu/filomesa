import { type ByteSize, parseByteSize } from "@/types/semantic-types.gen";

export const sumByteSizes = (values: Iterable<ByteSize>): ByteSize => {
  let rawSize = 0;
  for (const value of values) {
    rawSize += value;
  }
  return parseByteSize(rawSize);
};
