interface Empty {}
interface User<T> extends Base { readonly id: string; name?: T; }
export interface Exported { a: 1 }
declare module "x" { interface Inner { b: 2 } }
type Alias = { interface: string };
abstract class Shape { abstract area(): number; static count = 0; #secret = 1; get size() { return 1 } set size(v) {} }
@Component({ selector: "app-root" })
export class App extends Shape implements User<string> {
  @Input() name: string;
  @Output("changed") changed = new EventEmitter<string>();
  constructor(private readonly log: Logger) { super(); }
  area() { console.log("in a class"); return 0; }
  async load() { try { await this.log.flush(); } catch {} finally { done(); } }
  private async *stream() { yield 1; yield* other(); }
}
enum Color { Red, Green = "green" }
const enum Fast { A }
namespace NS { export const x = 1 }
function plain() { return 1 }
async function waits() { await ready; for await (const x of xs) {} }
function outer() { const inner = async () => { await deep; }; }
function* gen() { yield 1 }
export default function () {}
export const arrow = async (a, b) => { return a };
export const arrow2 = async a => a;
export const arrow3 = (a) => a;
const fnExpr = function named() {};
let untyped, typed: number = 1;
var old = 1;
