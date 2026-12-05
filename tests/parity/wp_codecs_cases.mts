// Run beside ExaDev/documents.js's pinned test-support/build-wpd.ts with tsx.
// The destination directory is the first argument.
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { buildWpdFile, text, variableFunction, word, wordString } from "./build-wpd.ts";
import type { WpdPacketSpec } from "./build-wpd.ts";

const eol = 0xcc;
const beginning = [...text("BEFORE ledger"), eol];
const ending = [...text("AFTER ledger"), eol];

function emit(number: number, feature: number[], packets: WpdPacketSpec[] = []) {
  const name = "WPD-" + String(number).padStart(3, "0") + ".wpd";
  writeFileSync(join(process.argv[2], name), buildWpdFile([...beginning, ...feature, ...ending], packets));
}

emit(16, [...text("Book"), 0x82, ...text("keeper North47"), eol]);
emit(24, [...text("AB"), 0x84, ...text("North47"), eol]);
emit(152, [...text("Left North47"), 0xc7, ...text("Right North47"), eol]);

const header = [...text("North47"), eol];
const packet = new Uint8Array(10 + header.length);
const fields = new DataView(packet.buffer);
fields.setUint16(0, 1, true);
fields.setUint32(2, 10, true);
fields.setUint32(6, header.length, true);
packet.set(header, 10);
const headerB = variableFunction({group: 0xd6, subgroup: 1, prefixIds: [1], nonDeletable: [3, 0]});
emit(56, [...headerB, ...text("Body North47"), eol], [{packetType: 8, bytes: packet}]);

const target = new TextEncoder().encode("https://example.org/reports/North47\0");
const on = variableFunction({group: 0xd4, subgroup: 52, prefixIds: [1, 2], nonDeletable: [1]});
const off = variableFunction({group: 0xd4, subgroup: 53});
on[4] |= 2;
off[4] |= 2;
emit(136, [...on, ...text("Open North47"), ...off, eol], [
  {packetType: 7, bytes: target}, {packetType: 23, bytes: new Uint8Array(2)}
]);

function stylePacket(level: number): WpdPacketSpec {
  const name = wordString("Heading " + level);
  const description = wordString("Level " + level);
  const bytes = new Uint8Array(32 + name.length + description.length);
  const fields = new DataView(bytes.buffer);
  fields.setUint16(0, 1, true);
  fields.setUint16(4, 4, true);
  fields.setUint32(6, bytes.length, true);
  bytes[26] = 3; // paragraph style
  bytes[27] = 6; // system style, ends on Enter
  fields.setUint16(28, 0x4100 + level, true);
  fields.setUint16(30, 32 + name.length, true);
  bytes.set(name, 32);
  bytes.set(description, 32 + name.length);
  return {packetType: 0x30, flags: 9, bytes};
}

function heading(level: number, label: string) {
  const begin = variableFunction({group: 0xdd, subgroup: 10, prefixIds: [level],
    nonDeletable: [...word(0x4100 + level), 67 + level]});
  const end = variableFunction({group: 0xdd, subgroup: 11});
  begin[4] |= 3;
  end[4] |= 3;
  return [...begin, ...text(label), ...end, eol];
}

const styles = [1, 2, 3].map(stylePacket);
emit(88, [...heading(1, "North47"), ...heading(2, "West"), ...heading(3, "Summary"),
  ...heading(2, "East"), ...heading(3, "Summary")], styles);
emit(160, [...heading(1, "Empty North47"), ...heading(1, "Full North47"), ...text("Body North47"), eol], [styles[0]]);

function numberedSection(label: string) {
  const restart = variableFunction({group: 0xd8, subgroup: 6, nonDeletable: [1, 0, ...word(1)]});
  const body = [...heading(1, label), ...restart];
  for (const n of [1, 2]) {
    const begin = variableFunction({group: 0xda, subgroup: 12, nonDeletable: [0]});
    const end = variableFunction({group: 0xda, subgroup: 13});
    begin[4] |= 3;
    end[4] |= 3;
    body.push(...begin, ...text(String(n)), ...end, ...text(". North47 item " + n), eol);
  }
  return body;
}
emit(96, [...numberedSection("West North47"), ...numberedSection("East North47")], [styles[0]]);
