import * as React from "react";
export function App({ items }: Props) {
  const [state, setState] = useState<string>("initial");
  const [other, setOther] = useState("effect");
  useEffect(() => { document.title = state }, []);
  useEffect(() => { const t = setTimeout(() => tick(), 10); return () => clearTimeout(t) }, [state]);
  useEffect(load, []);
  useEffect(load, [ /* none */ ]);
  return (
    <>
      <Button kind="primary" onClick={() => save()}>Save</Button>
      <Button>{items.map((item) => <Item key={item.id} {...item} />)}</Button>
      <Button disabled />
      <Text>hello &amp; goodbye</Text>
      <Text title="effect">plain text</Text>
      <UI.Button>member</UI.Button>
      <input type="text" data-test-id='x' />
      {cond ? <A /> : <B />}
    </>
  );
}
const generic = <T,>(value: T) => value;
