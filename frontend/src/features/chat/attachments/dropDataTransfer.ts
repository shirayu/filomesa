export type DropDataTransferItem = {
  kind: string;
  getAsFile?: () => File | null;
  webkitGetAsEntry?: () => { isDirectory: boolean; name: string } | null;
};

export type DropDataTransfer = {
  files: ArrayLike<File>;
  items: Iterable<DropDataTransferItem> & { length: number };
};
