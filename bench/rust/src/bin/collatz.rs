// Integer loops: the Collatz steps of every number below a limit.
fn steps(start: u64) -> u64 {
    let mut x = start;
    let mut count = 0;
    while x != 1 {
        if x % 2 == 0 { x /= 2 } else { x = 3 * x + 1 }
        count += 1;
    }
    count
}

fn main() {
    let (mut total, mut longest) = (0u64, 0u64);
    for n in 1..4_000_000u64 {
        let s = steps(n);
        total += s;
        longest = longest.max(s);
    }
    println!("{total} {longest}");
}
