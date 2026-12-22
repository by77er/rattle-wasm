// Arrays and calls: a hand-written quicksort of pseudo-random numbers, then a hash of the result.
fn partition(v: &mut [u64], lo: usize, hi: usize) -> usize {
    let pivot = v[lo + (hi - lo) / 2];
    let (mut i, mut j) = (lo, hi);
    loop {
        while v[i] < pivot { i += 1; }
        while v[j] > pivot { j -= 1; }
        if i >= j { return j; }
        v.swap(i, j);
        i += 1;
        j -= 1;
    }
}

fn quicksort(v: &mut [u64], lo: usize, hi: usize) {
    if lo < hi {
        let p = partition(v, lo, hi);
        quicksort(v, lo, p);
        quicksort(v, p + 1, hi);
    }
}

fn main() {
    let n = 1_000_000;
    let mut hash: u64 = 14695981039346656037;
    let mut seed: u64 = 42;
    for _ in 0..8 {
        let v: Vec<u64> = (0..n)
            .map(|_| {
                seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
                seed >> 20
            })
            .collect();
        let mut v = v;
        quicksort(&mut v, 0, n - 1);
        for &x in &v {
            hash = (hash ^ x).wrapping_mul(1099511628211);
        }
    }
    println!("{hash}");
}
