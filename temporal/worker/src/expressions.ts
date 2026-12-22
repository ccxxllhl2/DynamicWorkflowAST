/** Deterministic condition evaluation. No eval(), no I/O. */

type Ctx = Record<string, unknown>;

export function evaluate(expression: string, context: Ctx): boolean {
  const parser = new Parser(expression);
  const value = parser.parseOr();
  parser.expectEnd();
  return Boolean(resolve(value, context));
}

type Node =
  | { kind: "literal"; value: unknown }
  | { kind: "name"; name: string }
  | { kind: "attr"; object: Node; attr: string }
  | { kind: "not"; value: Node }
  | { kind: "and"; items: Node[] }
  | { kind: "or"; items: Node[] }
  | { kind: "cmp"; op: string; left: Node; right: Node };

function resolve(node: Node, context: Ctx): unknown {
  switch (node.kind) {
    case "literal":
      return node.value;
    case "name":
      if (node.name === "true") return true;
      if (node.name === "false") return false;
      if (!(node.name in context)) throw new Error(`unknown name: ${node.name}`);
      return context[node.name];
    case "attr": {
      const value = resolve(node.object, context);
      if (value && typeof value === "object" && node.attr in (value as Ctx)) {
        return (value as Ctx)[node.attr];
      }
      throw new Error(`unknown attribute: ${node.attr}`);
    }
    case "not":
      return !resolve(node.value, context);
    case "and":
      return node.items.every((item) => Boolean(resolve(item, context)));
    case "or":
      return node.items.some((item) => Boolean(resolve(item, context)));
    case "cmp": {
      const left = resolve(node.left, context) as never;
      const right = resolve(node.right, context) as never;
      switch (node.op) {
        case "==":
          return left === right;
        case "!=":
          return left !== right;
        case ">":
          return left > right;
        case ">=":
          return left >= right;
        case "<":
          return left < right;
        case "<=":
          return left <= right;
        default:
          throw new Error(`unsupported operator: ${node.op}`);
      }
    }
  }
}

class Parser {
  private readonly tokens: string[];
  private index = 0;

  constructor(source: string) {
    this.tokens = source.match(/==|!=|>=|<=|[()<>]|[A-Za-z_][A-Za-z0-9_]*|\d+(?:\.\d+)?|'(?:\\'|[^'])*'|"(?:\\"|[^"])*"|and|or|not|\./g) ?? [];
    if (this.tokens.join("").length !== source.replace(/\s+/g, "").length) {
      throw new Error(`unsupported expression: ${source}`);
    }
  }

  parseOr(): Node {
    const items = [this.parseAnd()];
    while (this.peek() === "or") {
      this.index += 1;
      items.push(this.parseAnd());
    }
    return items.length === 1 ? items[0] : { kind: "or", items };
  }

  private parseAnd(): Node {
    const items = [this.parseNot()];
    while (this.peek() === "and") {
      this.index += 1;
      items.push(this.parseNot());
    }
    return items.length === 1 ? items[0] : { kind: "and", items };
  }

  private parseNot(): Node {
    if (this.peek() === "not") {
      this.index += 1;
      return { kind: "not", value: this.parseNot() };
    }
    return this.parseCmp();
  }

  private parseCmp(): Node {
    const left = this.parseAtom();
    const op = this.peek();
    if (op && ["==", "!=", ">", ">=", "<", "<="].includes(op)) {
      this.index += 1;
      return { kind: "cmp", op, left, right: this.parseAtom() };
    }
    return left;
  }

  private parseAtom(): Node {
    const token = this.peek();
    if (!token) throw new Error("unexpected end of expression");
    if (token === "(") {
      this.index += 1;
      const node = this.parseOr();
      if (this.peek() !== ")") throw new Error("missing )");
      this.index += 1;
      return this.parseAttr(node);
    }
    this.index += 1;
    let node: Node;
    if (token === "true" || token === "false") node = { kind: "literal", value: token === "true" };
    else if (/^\d/.test(token)) node = { kind: "literal", value: Number(token) };
    else if ((token.startsWith("'") && token.endsWith("'")) || (token.startsWith('"') && token.endsWith('"'))) {
      node = { kind: "literal", value: token.slice(1, -1) };
    } else node = { kind: "name", name: token };
    return this.parseAttr(node);
  }

  private parseAttr(node: Node): Node {
    while (this.peek() === ".") {
      this.index += 1;
      const attr = this.peek();
      if (!attr) throw new Error("missing attribute");
      this.index += 1;
      node = { kind: "attr", object: node, attr };
    }
    return node;
  }

  expectEnd(): void {
    if (this.index !== this.tokens.length) throw new Error("unsupported expression");
  }

  private peek(): string | undefined {
    return this.tokens[this.index];
  }
}
