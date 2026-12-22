import type { IRNode } from "../types";

export interface BlockCell {
  blockId: string;
  title: string;
  kind: string;
  node: IRNode;
}

export interface BlockLink {
  from: string;
  to: string;
  label: string;
  loop?: boolean;
}

export interface BlockView {
  cells: BlockCell[];
  links: BlockLink[];
}

function titleOf(node: IRNode): string {
  const raw = node.block_id || node.type;
  return raw.replace(/_/g, " ").replace(/\b\w/g, (char) => char.toUpperCase());
}

function leaves(node: IRNode | undefined, cells: BlockCell[]): void {
  if (!node) return;
  if (node.type === "agent" || node.type === "tool" || node.type === "hitl" || node.type === "subworkflow") {
    if (node.block_id && !cells.some((cell) => cell.blockId === node.block_id)) {
      cells.push({ blockId: node.block_id, title: titleOf(node), kind: node.type, node });
    }
    return;
  }
  if (node.type === "sequence") {
    for (const step of node.steps || []) leaves(step, cells);
    return;
  }
  if (node.type === "parallel") {
    for (const branch of node.branches || []) leaves(branch, cells);
    return;
  }
  if (node.type === "condition") {
    leaves(node.true_branch, cells);
    leaves(node.false_branch, cells);
    return;
  }
  if (node.type === "loop") leaves(node.body, cells);
}

function firstId(node: IRNode | undefined): string {
  const cells: BlockCell[] = [];
  leaves(node, cells);
  return cells[0]?.blockId || "";
}

function lastId(node: IRNode | undefined): string {
  const cells: BlockCell[] = [];
  leaves(node, cells);
  return cells[cells.length - 1]?.blockId || "";
}

function connect(links: BlockLink[], from: string, to: string, label = "", loop = false): void {
  if (!from || !to) return;
  links.push({ from, to, label, loop });
}

function walk(node: IRNode | undefined, links: BlockLink[], incoming: string, label: string): string {
  if (!node) return incoming;
  if (node.type === "agent" || node.type === "tool" || node.type === "hitl" || node.type === "subworkflow") {
    const id = node.block_id || "";
    connect(links, incoming, id, label);
    return id;
  }
  if (node.type === "sequence") {
    let current = incoming;
    let edgeLabel = label;
    for (const step of node.steps || []) {
      current = walk(step, links, current, edgeLabel);
      edgeLabel = "";
    }
    return current;
  }
  if (node.type === "parallel") {
    const exits: string[] = [];
    for (const branch of node.branches || []) {
      exits.push(walk(branch, links, incoming, label || "parallel"));
    }
    return exits[exits.length - 1] || incoming;
  }
  if (node.type === "condition") {
    const expression = node.expression || "condition";
    walk(node.true_branch, links, incoming, `${expression}`);
    walk(node.false_branch, links, incoming, `not (${expression})`);
    return lastId(node.true_branch) || lastId(node.false_branch) || incoming;
  }
  if (node.type === "loop") {
    const start = firstId(node.body);
    const end = walk(node.body, links, incoming, label);
    const back = node.until ? `rewrite until ${node.until}` : "rewrite";
    connect(links, end, start, back, true);
    return end;
  }
  return incoming;
}

export function buildBlockView(root: IRNode): BlockView {
  const cells: BlockCell[] = [];
  leaves(root, cells);
  const links: BlockLink[] = [];
  walk(root, links, "", "");
  return { cells, links: links.filter((link) => link.from && link.to) };
}

export function findBlock(root: IRNode, blockId: string): IRNode | null {
  const cells: BlockCell[] = [];
  leaves(root, cells);
  return cells.find((cell) => cell.blockId === blockId)?.node || null;
}
