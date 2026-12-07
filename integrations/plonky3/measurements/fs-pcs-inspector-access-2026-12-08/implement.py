from pathlib import Path
w=Path(__file__).resolve().parent
p=w/'after/nir/transcript.rs'
s=p.read_text()
old='''        let inspection = self.inspection.upgrade()
            .ok_or(TranscriptError::InspectionUnavailable)?;
        let origin = {
'''
new='''        let inspection = self.inspection.upgrade()
            .ok_or(TranscriptError::InspectionUnavailable)?;
        Self::record_origin_in(&inspection, operation, compute)
    }

    // borrow a matching owner's journal without extending its lifetime or changing foreign operands
    #[inline(never)]
    fn record_origin_with_inspector<B, U>(
        &self,
        inspector: &TranscriptInspector<B>,
        operation: OriginOperation,
        compute: impl FnOnce() -> Result<U, TranscriptError>
    ) -> Result<(U, usize), TranscriptError> {
        if std::ptr::eq(self.inspection.as_ptr(), Arc::as_ptr(&inspector.inspection)) {
            Self::record_origin_in(&inspector.inspection, operation, compute)
        } else {
            self.record_origin(operation, compute)
        }
    }

    #[inline(always)]
    fn record_origin_in<U>(
        inspection: &Mutex<OriginJournal>,
        operation: OriginOperation,
        compute: impl FnOnce() -> Result<U, TranscriptError>
    ) -> Result<(U, usize), TranscriptError> {
        let origin = {
'''
assert s.count(old)==1;s=s.replace(old,new)
a=s.index('        self.ensure_same_transcript_id(other)?;',s.index('    fn binary_result<'))
b=s.index('        let (value, origin_id) = self.record_origin(operation(left, right), compute)?;',a)
validation=s[a:b]
s=s[:a]+'''        let Some(operation) = self.binary_operation(other, operation)? else {
            return Ok((compute()?, None));
        };
'''+s[b:].replace('self.record_origin(operation(left, right), compute)?','self.record_origin(operation, compute)?',1)
validation=validation.replace('return Ok((compute()?, None));','return Ok(None);')
method='''    #[inline(always)]
    fn binary_operation<U>(
        &self,
        other: &TaggedValue<U>,
        operation: fn(usize, usize) -> OriginOperation
    ) -> Result<Option<OriginOperation>, TranscriptError> {
'''+validation+'''        Ok(Some(operation(left, right)))
    }

'''
pos=s.index('    #[inline(always)]\n    fn binary_result<');s=s[:pos]+method+s[pos:]
a=s.index('        self.ensure_same_transcript_id(second)?;',s.index('    fn record_ternary<'))
b=s.index('        let (value, origin_id) = self.record_origin(operation(first_id, second_id, third_id), compute)?;',a)
validation=s[a:b]
s=s[:a]+'''        let Some(operation) = self.ternary_operation(second, third, operation)? else {
            return Ok(TaggedValue::new(compute()?, self.transcript_id));
        };
'''+s[b:].replace('self.record_origin(operation(first_id, second_id, third_id), compute)?','self.record_origin(operation, compute)?',1)
validation=validation.replace('return Ok(TaggedValue::new(compute()?, self.transcript_id));','return Ok(None);')
method='''    #[inline(always)]
    fn ternary_operation<U, V>(
        &self,
        second: &TaggedValue<U>,
        third: &TaggedValue<V>,
        operation: fn(usize, usize, usize) -> OriginOperation
    ) -> Result<Option<OriginOperation>, TranscriptError> {
'''+validation+'''        Ok(Some(operation(first_id, second_id, third_id)))
    }

'''
pos=s.index('    #[inline(always)]\n    fn record_ternary<');s=s[:pos]+method+s[pos:]
methods='''
    /// apply map using an already borrowed inspector when it owns this value's journal
    ///
    /// this is an optional access hint, not a transfer to another transcript
    /// a different inspector falls back to the value's own context, including lifetime checks
    /// validation, callback execution outside the lock and append order match map
    /// the callback has the same explicit-operand contract as map
    pub fn map_with_inspector<B, U>(
        &self,
        inspector: &TranscriptInspector<B>,
        operation: impl FnOnce(&T) -> U
    ) -> Result<TaggedValue<U>, TranscriptError> {
        if self.transcript_id.is_nil() {
            return Ok(TaggedValue::new(operation(&self.value), self.transcript_id));
        }
        let operand = self.origin_id.ok_or(TranscriptError::InspectionUnavailable)?;
        let (value, origin_id) = self.record_origin_with_inspector(
            inspector, OriginOperation::NativeUnary(operand), || Ok(operation(&self.value))
        )?;
        Ok(self.tag_result(value, Some(origin_id)))
    }

    /// compute sub_mul with the same checks and history, borrowing a matching inspector
    /// a different inspector is only an unused hint and does not replace operand provenance
    #[allow(private_bounds)]
    pub fn sub_mul_with_inspector<B, U, V, D, R>(
        &self,
        inspector: &TranscriptInspector<B>,
        other: impl Borrow<TaggedValue<U>>,
        factor: impl Borrow<TaggedValue<V>>
    ) -> Result<TaggedValue<R>, TranscriptError>
    where
        T: CheckedSub<U, Output = D>,
        D: CheckedMul<V, Output = R>
    {
        let other = other.borrow();
        let factor = factor.borrow();
        let compute = || {
            let difference = self.value.checked_sub(&other.value)?;
            difference.checked_mul(&factor.value)
        };
        let Some(operation) = self.ternary_operation(other, factor, OriginOperation::SubMul)? else {
            return Ok(TaggedValue::new(compute()?, self.transcript_id));
        };
        let (value, origin_id) = self.record_origin_with_inspector(inspector, operation, compute)?;
        Ok(self.tag_result(value, Some(origin_id)))
    }
'''
for name,op,trait,checked in [('add','Add','CheckedAdd','checked_add'),('mul','Mul','CheckedMul','checked_mul')]:
 methods+=f'''
    /// perform {name} with the same checks, borrowing a matching inspector and consuming the right operand
    /// only its service link moves into the result, native operands retain their usual clone and drop behavior
    /// a different inspector falls back to the value's own context
    #[allow(private_bounds)]
    pub fn {name}_with_inspector<B, U, R>(
        &self,
        inspector: &TranscriptInspector<B>,
        other: TaggedValue<U>
    ) -> Result<TaggedValue<R>, TranscriptError>
    where T: {trait}<U, Output = R> {{
        let (value, origin_id) = match self.binary_operation(&other, OriginOperation::{op})? {{
            Some(operation) => {{
                let (value, id) = self.record_origin_with_inspector(inspector, operation, || {{
                    self.value.{checked}(&other.value)
                }})?;
                (value, Some(id))
            }}
            None => (self.value.{checked}(&other.value)?, None)
        }};
        Ok(TaggedValue {{
            value,
            transcript_id: self.transcript_id,
            origin_id,
            inspection: if origin_id.is_some() {{ other.inspection }} else {{ Weak::new() }}
        }})
    }}
'''
pos=s.index('\n}\n\nimpl TaggedValue {');s=s[:pos]+methods+s[pos:]
s=s.replace('#[path = "tests/support/pcs_arithmetic.rs"]', '#[path = "tests/support/pcs_arithmetic.rs"]',1)
pos=s.index('#[cfg(test)]\n#[path = "tests/support/pcs_arithmetic.rs"]')
s=s[:pos]+'''#[cfg(test)]
#[path = "tests/support/inspector_access.rs"]
mod inspector_access;

'''+s[pos:]
p.write_text(s)
p=w/'after/plonky3/challenger/src/fs/inspection.rs';s=p.read_text();pos=s.index('    /// declare an input from protocol structure')
s=s[:pos]+'''    /// borrow the existing inspector for repeated local arithmetic without a new owner or journal
    pub fn inspector(&self) -> Result<&TranscriptInspector<()>, TranscriptError> {
        self.inspector.as_ref().ok_or(TranscriptError::InspectionUnavailable)
    }

'''+s[pos:];p.write_text(s)
p=w/'after/plonky3/fri/src/two_adic_pcs.rs';s=p.read_text()
a=s.index('                        for (row, accumulated) in accumulator.iter_mut().enumerate() {')
b=s.index('                        counts[height] += width;',a)
old=s[a:b]
new=old.replace('                        for (row,','                        let inspector = inspection.inspector()?;\n                        for (row,',1).replace('compressed.map(|values| values[row])','compressed.map_with_inspector(inspector, |values| values[row])').replace('(rescale * row_value)?','rescale.mul_with_inspector(inspector, row_value)?').replace('point_data[point_index].map(|(_, inverse, _)| inverse[row])','point_data[point_index].map_with_inspector(inspector, |(_, inverse, _)| inverse[row])').replace('weighted.sub_mul(&row_value, &inverse)','weighted.sub_mul_with_inspector(inspector, &row_value, &inverse)').replace('(&*accumulated + contribution)?','accumulated.add_with_inspector(inspector, contribution)?')
s=s[:a]+new+s[b:];p.write_text(s)
print('implemented core borrowed access and PCS row loop')
