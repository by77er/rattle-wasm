// Arrays: the sieve of Eratosthenes, many times over.
fn count_primes(limit: usize) -> u64 {
    let mut composite = vec![false; limit];
    let mut count = 0;
    for p in 2..limit {
        // p <= limit / p keeps p * p in range on 32-bit targets too.
        if !composite[p] {
            count += 1;
            let mut m = if p <= limit / p { p * p } else { limit };
            while m < limit {
                composite[m] = true;
                m += p;
            }
        }
    }
    count
}

fn main() {
    let total: u64 = (0..200).map(|round| count_primes(1_000_000 + round)).sum();
    println!("{total}");
}
