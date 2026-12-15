try { risky() } catch (e) { }
try { risky() } catch (e) { handle(e) }
try { risky() } catch { }
try { risky() } finally { cleanup() }
throw new Error("plain");
throw new Error(`template ${x}`);
throw new Error();
throw new Error("two", { cause });
throw new TypeError("type");
throw /* comment */ new /* here */ Error("commented");
throw error;
for (const x of xs) { if (x) continue; break }
for (const k in obj) {}
for (let i = 0; i < 10; i++) {}
while (true) { work() }
do { work() } while (again);
switch (x) { case 1: one(); break; case "two": two(); default: none() }
label: for (;;) { break label }
if (a) b(); else if (c) d(); else e();
debugger;
// ast-grep-ignore
throw new Error("ignored by a scan");
throw new Error("kept"); // ast-grep-ignore: other-rule
