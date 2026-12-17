// diagnostic copies only, run separately from timing and heap measurements
impl Drop for OriginJournal {
    fn drop(&mut self) {
        use sha3::{Digest, Sha3_256};

        if self.is_empty() {
            return;
        }

        // encode logical values independently of addresses, layout and chunk capacity
        struct History(Sha3_256);

        impl History {
            fn byte(&mut self, value: u8) {
                self.0.update([value]);
            }

            fn number(&mut self, value: usize) {
                self.0.update((value as u64).to_le_bytes());
            }

            fn optional(&mut self, value: Option<usize>) {
                self.byte(u8::from(value.is_some()));
                if let Some(value) = value {
                    self.number(value);
                }
            }

            fn sequence(&mut self, values: &[usize]) {
                self.number(values.len());
                for &value in values {
                    self.number(value);
                }
            }

            fn operands(&mut self, tag: u8, values: &[usize]) {
                self.byte(tag);
                self.sequence(values);
            }

            // stable operation tags keep operand order, duplicates and optional sources
            fn operation(&mut self, operation: &OriginOperation) {
                use OriginOperation::*;
                match operation {
                    Registered { element_index, source } => {
                        self.byte(0);
                        self.number(*element_index);
                        self.optional(*source);
                    }
                    CommittedValue { commitment, source } => {
                        self.byte(1);
                        self.number(*commitment);
                        self.optional(*source);
                    }
                    LocalInput => self.operands(2, &[]),
                    Constant => self.operands(3, &[]),
                    Add(a, b) => self.operands(4, &[*a, *b]),
                    Sub(a, b) => self.operands(5, &[*a, *b]),
                    Mul(a, b) => self.operands(6, &[*a, *b]),
                    MulSum(a, b, c) => self.operands(7, &[*a, *b, *c]),
                    SubMul(a, b, c) => self.operands(8, &[*a, *b, *c]),
                    Modulo(a, b) => self.operands(9, &[*a, *b]),
                    Collection(sources) => self.operands(10, sources.as_ref()),
                    ListElement { list, index } => self.operands(11, &[*list, *index]),
                    ModPowUntrackedParameters(a) => self.operands(12, &[*a]),
                    NativeUnary(a) => self.operands(13, &[*a]),
                    NativeBinary(a, b) => self.operands(14, &[*a, *b]),
                    #[cfg(test)]
                    TestInput => self.operands(15, &[])
                }
            }
        }

        // count each retained allocation once, independent of the number of arc handles
        let mut round_sets = std::collections::HashSet::new();
        let mut source_sets = std::collections::HashSet::new();
        let mut round_bytes = 0;
        let mut source_bytes = 0;
        let mut slots = 0;
        let mut counted = 0;
        let mut compact_entries = 0usize;
        let header = 2 * size_of::<usize>();
        for block in self.chunks.iter().chain(std::iter::once(&self.current)) {
            slots += block.capacity();
            counted += block.len();
            for entry in block {
                compact_entries += usize::from(entry.history_is_compact());
                if let Some((pointer, payload)) = entry.history_allocation() {
                    if round_sets.insert(pointer) {
                        round_bytes += header + HISTORY_ROUND_METADATA + payload;
                    }
                }
                if let OriginOperation::Collection(set) = &entry.operation {
                    if source_sets.insert(Arc::as_ptr(set) as *const ()) {
                        source_bytes += header + std::mem::size_of_val(&**set);
                    }
                }
            }
        }
        let entries = self.len();
        assert_eq!(counted, entries);
        let labels = self.labels.len();
        let warnings = self.warnings.len();
        let mut history = History(Sha3_256::new());
        history.0.update(b"fs-origin-journal-v1\0");
        history.byte(match self.cross_round_policy {
            CrossRoundPolicy::Error => 0,
            CrossRoundPolicy::Warning => 1
        });
        history.number(entries);
        let blocks = self.chunks.iter().chain(std::iter::once(&self.current));
        let mut storage = [0usize; 64];
        for (id, entry) in blocks.flatten().enumerate() {
            history.number(id);
            history.operation(&entry.operation);
            let rounds = entry.history_rounds(&mut storage);
            history.byte(u8::from(rounds.is_some()));
            if let Some(rounds) = rounds {
                history.sequence(rounds);
            }
            history.optional(entry.history_latest());
            history.number(entry.history_required());
        }
        history.number(labels);
        for label in &self.labels {
            history.number(label.len());
            history.0.update(label.as_bytes());
        }
        history.number(warnings);
        for warning in &self.warnings {
            history.optional(warning.operation_id);
            history.number(warning.left);
            history.number(warning.right);
        }
        let digest = history.0.finalize();
        eprintln!("ORIGIN_HISTORY entries={entries} labels={labels} warnings={warnings} digest={digest:x}");
        eprintln!(
            "ORIGIN_INVENTORY slots={slots} entry_bytes={} completed_chunks={} current_len={} current_capacity={} directory_bytes={} label_slots_bytes={} warning_bytes={} unique_round_sets={} round_set_bytes={round_bytes} unique_source_sets={} source_set_bytes={source_bytes} round_metadata_per_set={HISTORY_ROUND_METADATA} compact_entries={compact_entries}",
            size_of::<ValueOrigin>(), self.chunks.len(), self.current.len(), self.current.capacity(),
            self.chunks.capacity() * size_of::<Vec<ValueOrigin>>(),
            self.labels.capacity() * size_of::<Arc<str>>(),
            self.warnings.capacity() * size_of::<WarningRecord>(), round_sets.len(), source_sets.len()
        );
    }
}
