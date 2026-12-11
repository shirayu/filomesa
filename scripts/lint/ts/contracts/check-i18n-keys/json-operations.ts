import fs from "node:fs/promises";
import path from "node:path";

export async function removeUnusedKeys(unusedKeys: string[], translationFilePath: string): Promise<void> {
  // Group unused keys by their JSON file path
  const keysByFile = await groupKeysByJsonFile(unusedKeys, translationFilePath);

  // Remove keys from each JSON file
  for (const [filePath, keys] of keysByFile.entries()) {
    await removeKeysFromJsonFile(filePath, keys);
  }
}

async function groupKeysByJsonFile(unusedKeys: string[], translationFilePath: string): Promise<Map<string, string[]>> {
  const keysByFile = new Map<string, string[]>();

  // Find all JSON files in the translation directory
  const jsonFiles = await findJsonFiles(translationFilePath);

  for (const unusedKey of unusedKeys) {
    // Try to find which JSON file contains this key
    for (const jsonFile of jsonFiles) {
      const relativeKey = await getRelativeKeyForFile(jsonFile, unusedKey, translationFilePath);
      if (relativeKey !== null) {
        if (!keysByFile.has(jsonFile)) {
          keysByFile.set(jsonFile, []);
        }
        keysByFile.get(jsonFile)!.push(relativeKey);
        break;
      }
    }
  }

  return keysByFile;
}

async function findJsonFiles(dir: string): Promise<string[]> {
  const files: string[] = [];

  const walk = async (currentDir: string): Promise<void> => {
    const entries = await fs.readdir(currentDir, { withFileTypes: true });

    for (const entry of entries) {
      const fullPath = path.join(currentDir, entry.name);

      if (entry.isDirectory()) {
        await walk(fullPath);
      } else if (entry.isFile() && entry.name.endsWith(".json")) {
        files.push(fullPath);
      }
    }
  };

  await walk(dir);
  return files;
}

async function getRelativeKeyForFile(
  jsonFilePath: string,
  fullKey: string,
  translationFilePath: string,
): Promise<string | null> {
  try {
    const content = await fs.readFile(jsonFilePath, "utf-8");
    const jsonData = JSON.parse(content) as Record<string, unknown>;

    // Calculate the prefix for this JSON file based on its path
    const relativePath = path.relative(translationFilePath, jsonFilePath);
    const pathParts = relativePath.split(path.sep);

    // Remove .json extension from the last part
    // regex: justified - parses repository source for repository analysis or contract tooling
    pathParts[pathParts.length - 1] = pathParts[pathParts.length - 1].replace(/\.json$/, "");

    // Build the expected prefix
    const prefix = pathParts.join(".");

    // Try multiple strategies to find the key in this file:

    // Strategy 1: Standard nested key (e.g., "chat.roles.user" -> "roles.user" in chat/roles.json)
    if (fullKey.startsWith(`${prefix}.`)) {
      const relativeKey = fullKey.slice(prefix.length + 1);
      if (keyExistsInObject(relativeKey, jsonData)) {
        return relativeKey;
      }
    }

    // Strategy 2: Check if the last part of fullKey matches a key in this file
    // This handles spread patterns like chat/common.json spreading into chat.*
    // For example: "chat.newChat" could be in chat/common.json as "newChat"
    const fullKeyParts = fullKey.split(".");
    const namespace = pathParts[0];
    if (fullKeyParts.length > 1 && fullKeyParts[0] === namespace) {
      // Check if removing the first part(s) matches the file structure
      for (let i = 1; i < fullKeyParts.length; i++) {
        const possibleKey = fullKeyParts.slice(i).join(".");
        if (keyExistsInObject(possibleKey, jsonData)) {
          return possibleKey;
        }
      }
    }

    // Strategy 3: Direct key match (for root-level keys)
    if (keyExistsInObject(fullKey, jsonData)) {
      return fullKey;
    }

    return null;
  } catch {
    return null;
  }
}

function keyExistsInObject(key: string, obj: Record<string, unknown>): boolean {
  const parts = key.split(".");
  let current: unknown = obj;

  for (const part of parts) {
    if (typeof current !== "object" || current === null || !(part in current)) {
      return false;
    }
    current = (current as Record<string, unknown>)[part];
  }

  return true;
}

async function removeKeysFromJsonFile(jsonFilePath: string, keys: string[]): Promise<void> {
  try {
    const content = await fs.readFile(jsonFilePath, "utf-8");
    const jsonData = JSON.parse(content) as Record<string, unknown>;

    // Remove each key from the JSON data
    for (const key of keys) {
      removeKeyFromObject(jsonData, key);
    }

    // Write the updated JSON back to the file
    const formattedJson = `${JSON.stringify(jsonData, null, 2)}\n`;
    await fs.writeFile(jsonFilePath, formattedJson, "utf-8");

    const relativePath = path.relative(process.cwd(), jsonFilePath);
    console.log(`  Updated: ${relativePath} (removed ${keys.length} key(s))`);
  } catch (error) {
    console.warn(`Failed to update ${jsonFilePath}:`, error);
  }
}

function removeKeyFromObject(obj: Record<string, unknown>, keyPath: string): void {
  const parts = keyPath.split(".");

  // Handle single-level keys
  if (parts.length === 1) {
    delete obj[keyPath];
    return;
  }

  const lastKey = parts.pop()!;

  // Navigate to the parent object
  let current = obj;
  for (const part of parts) {
    if (typeof current !== "object" || current === null || !(part in current)) {
      return; // Key path doesn't exist
    }
    current = current[part] as Record<string, unknown>;
  }

  // Remove the key
  if (typeof current === "object" && current !== null && lastKey in current) {
    delete current[lastKey];

    // Remove empty parent objects recursively
    cleanupEmptyObjects(obj, parts);
  }
}

function cleanupEmptyObjects(obj: Record<string, unknown>, pathParts: string[]): void {
  if (pathParts.length === 0) return;

  let current = obj;
  const path = [...pathParts];
  const lastKey = path.pop()!;

  // Navigate to the parent of the object to check
  for (const part of path) {
    if (typeof current !== "object" || current === null || !(part in current)) {
      return;
    }
    current = current[part] as Record<string, unknown>;
  }

  // Check if the object at lastKey is empty and remove it
  const targetObj = current[lastKey];
  if (typeof targetObj === "object" && targetObj !== null && !Array.isArray(targetObj)) {
    const targetRecord = targetObj as Record<string, unknown>;
    if (Object.keys(targetRecord).length === 0) {
      delete current[lastKey];
      // Recursively check parent objects
      cleanupEmptyObjects(obj, path);
    }
  }
}
