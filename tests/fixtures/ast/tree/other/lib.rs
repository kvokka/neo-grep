use std::io::{self, Read};
fn main() -> Result<()> { println!("effect"); run().unwrap(); Ok(()) }
pub async fn load(x: &str) -> Result<String, Error> { let y = x.parse::<u32>()?; Ok(y.to_string()) }
impl Read for Thing { fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> { unsafe { zero() } } }
fn quiet() { let _ = "effect"; match x { Some(v) => v, None => return } }
