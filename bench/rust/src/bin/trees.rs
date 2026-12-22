// Allocation: build and walk binary trees of boxes, as in the binary-trees benchmark.
struct Node {
    left: Option<Box<Node>>,
    right: Option<Box<Node>>,
}

fn make(depth: u32) -> Box<Node> {
    if depth == 0 {
        Box::new(Node { left: None, right: None })
    } else {
        Box::new(Node { left: Some(make(depth - 1)), right: Some(make(depth - 1)) })
    }
}

fn check(node: &Node) -> u64 {
    1 + node.left.as_deref().map_or(0, check) + node.right.as_deref().map_or(0, check)
}

fn main() {
    let mut total = 0;
    for _ in 0..200 {
        let tree = make(std::hint::black_box(16));
        total += check(&tree);
    }
    println!("{total}");
}
