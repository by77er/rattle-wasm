// Calls: naive recursive Fibonacci.
fn fib(n: u64) -> u64 {
    if n < 2 { n } else { fib(n - 1) + fib(n - 2) }
}

fn main() {
    // black_box keeps LLVM from folding the call away; the Rattle program has a literal too.
    println!("{}", fib(std::hint::black_box(41)));
}
