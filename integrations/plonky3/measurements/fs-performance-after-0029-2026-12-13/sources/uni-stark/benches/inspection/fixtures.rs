use p3_air::{Air, AirBuilder, BaseAir, WindowAccess};
use p3_field::PrimeField64;
use p3_matrix::dense::RowMajorMatrix;

// these fixtures preserve the constraints in fib_air.rs and preprocessed_no_next_row.rs
pub struct FibonacciAir;

impl<F> BaseAir<F> for FibonacciAir {
    fn width(&self) -> usize { 2 }
    fn num_public_values(&self) -> usize { 3 }
    fn max_constraint_degree(&self) -> Option<usize> { Some(2) }
}

impl<AB: AirBuilder> Air<AB> for FibonacciAir {
    fn eval(&self, builder: &mut AB) {
        let main = builder.main();
        let local = main.current_slice();
        let next = main.next_slice();
        let public_values = builder.public_values();
        let (a, b, x) = (public_values[0], public_values[1], public_values[2]);
        let mut first = builder.when_first_row();
        first.assert_eq(local[0], a);
        first.assert_eq(local[1], b);
        let mut transition = builder.when_transition();
        transition.assert_eq(local[1], next[0]);
        transition.assert_eq(local[0] + local[1], next[1]);
        builder.when_last_row().assert_eq(local[1], x);
    }
}

pub fn fibonacci_trace<F: PrimeField64>(num_rows: usize) -> RowMajorMatrix<F> {
    let mut values = F::zero_vec(2 * num_rows);
    values[1] = F::ONE;
    for row in 1..num_rows {
        values[2 * row] = values[2 * row - 1];
        values[2 * row + 1] = values[2 * row - 2] + values[2 * row - 1];
    }
    RowMajorMatrix::new(values, 2)
}

pub struct CopyAir {
    pub num_rows: usize,
}

impl<F: PrimeField64> BaseAir<F> for CopyAir {
    fn width(&self) -> usize { 1 }
    fn preprocessed_width(&self) -> usize { 1 }
    fn preprocessed_trace(&self) -> Option<RowMajorMatrix<F>> {
        Some(copy_trace(self.num_rows))
    }
    fn main_next_row_columns(&self) -> Vec<usize> { vec![] }
    fn preprocessed_next_row_columns(&self) -> Vec<usize> { vec![] }
}

impl<AB: AirBuilder> Air<AB> for CopyAir
where
    AB::F: PrimeField64
{
    fn eval(&self, builder: &mut AB) {
        let local = builder.main().current(0).unwrap();
        let prepared = builder.preprocessed().current(0).unwrap();
        builder.assert_eq(local, prepared);
    }
}

pub fn copy_trace<F: PrimeField64>(num_rows: usize) -> RowMajorMatrix<F> {
    RowMajorMatrix::new((0..num_rows).map(F::from_usize).collect(), 1)
}
