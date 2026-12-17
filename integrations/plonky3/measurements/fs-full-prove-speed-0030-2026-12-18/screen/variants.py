from pathlib import Path
import shutil,sys
w=Path.cwd()
def get_source():
 return (w/'reference/nir/transcript.rs').read_text()
def hints(s):
 return s.replace('impl ValueOrigin {\n    #[inline]\n    fn from_operation(', 'impl ValueOrigin {\n    fn from_operation(')
def separate(s):
 old='''impl ValueOrigin {
    #[inline]
    fn from_operation(
        operation: OriginOperation,
        origins: &OriginJournal
    ) -> Result<Self, TranscriptError> {
        let get = |id| origins.get(id).ok_or(TranscriptError::InspectionUnavailable);
        let rounds = match operation {'''
 assert old in s
 s=s.replace(old,'''impl ValueOrigin {
    fn from_operation(
        operation: OriginOperation,
        origins: &OriginJournal
    ) -> Result<Self, TranscriptError> {
        let rounds = Self::operation_rounds(&operation, origins)?;
        Ok(Self { operation, rounds })
    }

    fn operation_rounds(
        operation: &OriginOperation,
        origins: &OriginJournal
    ) -> Result<RoundSummary, TranscriptError> {
        let get = |id| origins.get(id).ok_or(TranscriptError::InspectionUnavailable);
        let rounds = match *operation {''')
 s=s.replace('''        };
        Ok(Self { operation, rounds })
    }
}''','''        };
        Ok(rounds)
    }
}''')
 s=s.replace('''        let origin = {
            let origins = inspection.lock()
                .map_err(|_| TranscriptError::InspectionStatePoisoned)?;
            ValueOrigin::from_operation(operation, &origins)?
''','''        let rounds = {
            let origins = inspection.lock()
                .map_err(|_| TranscriptError::InspectionStatePoisoned)?;
            ValueOrigin::operation_rounds(&operation, &origins)?
''')
 s=s.replace('''        let origin_id = origins.push(origin);
        Ok((value, origin_id))''','''        let origin_id = origins.push(ValueOrigin { operation, rounds });
        Ok((value, origin_id))''')
 return s
def prepare(name, transform):
 path=w/name
 if not path.exists():shutil.copytree(w/'reference',path)
 s=transform(get_source())
 assert s!=get_source()
 (path/'nir/transcript.rs').write_text(s)
if __name__=='__main__':
 prepare('nohint',hints)
 prepare('split',separate)
def mergecheck(s):
    s=separate(s)
    s=s.replace('    fn check_interaction(\n','    #[inline(always)]\n    fn check_interaction(\n').replace('    fn different_inputs(&self, other: &Self)', '    #[inline]\n    fn different_inputs(&self, other: &Self)')
    s=s.replace('''        Err(TranscriptError::SuspiciousCrossRoundInteraction(
            self.describe(left, left_id), self.describe(right, right_id)
        ))''','''        Err(self.interaction_error(left, right, left_id, right_id))
    }

    #[cold]
    fn interaction_error(
        &self,
        left: &ValueOrigin,
        right: &ValueOrigin,
        left_id: usize,
        right_id: usize
    ) -> TranscriptError {
        TranscriptError::SuspiciousCrossRoundInteraction(
            self.describe(left, left_id), self.describe(right, right_id)
        )''')
    return s
def common(s):
    s=mergecheck(s)
    s=s.replace('    #[inline(always)]\n    fn check_interaction(\n','    fn check_interaction(\n')
    s=s.replace('''                origins.check_interaction(left_origin, right_origin, left, right)?;
                left_origin.rounds.merge(&right_origin.rounds)''','''                if let (
                    RoundSummary::Compact { mask: a, required: ra, latest: ca },
                    RoundSummary::Compact { mask: b, required: rb, latest: cb }
                ) = (&left_origin.rounds, &right_origin.rounds) {
                    let latest = *ca.max(cb);
                    let required = *ra.max(rb);
                    if origins.cross_round_policy == CrossRoundPolicy::Error
                        && latest.is_none_or(|round| round < required)
                        && *a != 0 && *b != 0 && a != b
                    {
                        return Err(origins.interaction_error(left_origin, right_origin, left, right));
                    }
                    RoundSummary::Compact { mask: a | b, required, latest }
                } else {
                    origins.check_interaction(left_origin, right_origin, left, right)?;
                    left_origin.rounds.merge_extended(&right_origin.rounds)
                }''')
    return s
def hot(s):
    s=mergecheck(s)
    s=s.replace('    fn operation_rounds(\n', '    #[inline(always)]\n    fn operation_rounds(\n')
    s=s.replace('    #[inline]\n    fn merge(&self, other: &Self)', '    #[inline(always)]\n    fn merge(&self, other: &Self)')
    s=s.replace('    #[inline]\n    fn check_interaction_with_challenge(', '    #[inline(always)]\n    fn check_interaction_with_challenge(')
    s=s.replace('    #[inline]\n    fn suspicious_interaction(', '    #[inline(always)]\n    fn suspicious_interaction(')
    i=s.index('            OriginOperation::MulSum(first, second, third) | OriginOperation::SubMul(first, second, third) => {',s.index('fn operation_rounds'))
    j=s.index('            OriginOperation::ModPowUntrackedParameters(base) | OriginOperation::NativeUnary(base) => {',i)
    k=s.index('            // registration metadata must',j)
    l=s.index('            OriginOperation::LocalInput | OriginOperation::Constant => RoundSummary::EMPTY',k)
    t=s.index('        };\n        Ok(rounds)',l)
    s=s[:i]+s[j:k]+'''            _ => return Self::other_rounds(operation, origins)
        };
        Ok(rounds)
    }

    fn other_rounds(
        operation: &OriginOperation,
        origins: &OriginJournal
    ) -> Result<RoundSummary, TranscriptError> {
        let get = |id| origins.get(id).ok_or(TranscriptError::InspectionUnavailable);
        let rounds = match *operation {
'''+s[i:j]+s[l:t].rstrip()+''',
            _ => return Err(TranscriptError::InspectionUnavailable)
'''+s[t:]
    return s
def direct(s):
    s=hot(s)
    s=s.replace('    #[inline(never)]\n    fn record_origin_with_inspector','    #[inline(always)]\n    fn record_origin_with_inspector')
    return s
def pair(s):
    return s.replace('    #[inline(never)]\n    fn record_origin_with_inspector','    #[inline(always)]\n    fn record_origin_with_inspector').replace('impl ValueOrigin {\n    #[inline]\n    fn from_operation','impl ValueOrigin {\n    #[inline(always)]\n    fn from_operation')
def tiny(s):
    s=pair(s)
    s=s.replace('    fn check_interaction(\n','    #[inline(always)]\n    fn check_interaction(\n')
    s=s.replace('    #[inline]\n    fn check_interaction_with_challenge(', '    #[inline(always)]\n    fn check_interaction_with_challenge(')
    s=s.replace('    #[inline]\n    fn suspicious_interaction(', '    #[inline(always)]\n    fn suspicious_interaction(')
    return s
