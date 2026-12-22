// Floats: the Mandelbrot set's escape times over a grid.
fn main() {
    let size = 1800;
    let step = 3.0 / 1800.0;
    let mut total: u64 = 0;
    let mut cy = -1.5;
    for _ in 0..size {
        let mut cx = -2.0;
        for _ in 0..size {
            let (mut x, mut y) = (0.0f64, 0.0f64);
            let mut i = 0;
            while i < 400 && x * x + y * y <= 4.0 {
                let t = x * x - y * y + cx;
                y = 2.0 * x * y + cy;
                x = t;
                i += 1;
            }
            total += i;
            cx += step;
        }
        cy += step;
    }
    println!("{total}");
}
