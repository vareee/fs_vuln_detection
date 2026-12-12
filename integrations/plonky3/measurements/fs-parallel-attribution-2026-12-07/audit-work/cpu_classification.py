"""classify sampled instructions without charging native callbacks or Rayon to the inspector"""

import re

METADATA_TYPES = ('fs_vuln_detection::transcript::OriginJournal',
                  'fs_vuln_detection::transcript::ValueOrigin',
                  'fs_vuln_detection::transcript::OriginOperation')
KERNEL_PREFIXES = ('p3_baby_bear::', 'p3_koala_bear::', 'p3_goldilocks::',
                   'p3_monty_31::', 'p3_field::', 'p3_matrix::', 'p3_dft::',
                   'p3_poseidon', 'p3_keccak::', 'p3_merkle_tree::',
                   'p3_symmetric::', 'p3_mds::', 'p3_util::', 'p3_interpolation::')


def first_physical(frames):
    leaf = frames[0]
    result = []
    for frame in frames:
        if (frame['module'], frame['address']) != (leaf['module'], leaf['address']):
            break
        result.append(frame)
    return result


def fn_base(fn):
    return fn.lstrip('<')


def direct_domain(frame):
    fn = fn_base(frame['function'])
    if fn.startswith(('rayon::', 'rayon_core::', 'p3_maybe_rayon::')):
        return 'rayon'
    # trait implementations of native arithmetic are not inspector bookkeeping
    if re.search(r' as fs_vuln_detection::transcript::Checked\w+', fn):
        return 'native'
    if fn.startswith('p3_challenger::fs::inspection::'):
        return 'inspection_integration'
    if fn.startswith(KERNEL_PREFIXES):
        return 'native'
    if fn.startswith('p3_'):
        return 'native'
    if fn.startswith('fs_vuln_detection::'):
        return 'inspector'
    return None


def operation_of(frames):
    functions = [fn_base(f['function']) for f in frames]
    # match the executing methods rather than generic type arguments
    if any(fn.startswith(('std::sys::sync::mutex::', 'std::sync::poison::mutex::Mutex<',
                          'std::sync::poison::mutex::MutexGuard<')) for fn in functions):
        return 'mutex'
    if any(fn.startswith(('alloc::sync::Arc<', 'alloc::sync::Weak<',
                          'core::ptr::drop_in_place<alloc::sync::Arc<',
                          'core::ptr::drop_in_place<alloc::sync::Weak<')) for fn in functions):
        return 'arc_weak'
    if any(fn.startswith('core::sync::atomic::') for fn in functions):
        return 'atomic'
    if any(fn.startswith(('alloc::alloc::', 'std::alloc::', '__rust_alloc',
                          '__rust_dealloc', '__rust_realloc', '__rdl_')) for fn in functions):
        return 'allocator'
    for f in frames:
        fn = fn_base(f['function'])
        domain = direct_domain(f)
        if domain == 'native':
            return 'native_kernel' if fn.startswith(KERNEL_PREFIXES) else 'protocol_or_integration'
        if domain == 'inspection_integration':
            return 'inspection_integration'
        if domain == 'rayon':
            return 'rayon_runtime'
        if domain == 'inspector':
            if '::OriginJournal::push' in fn or '::OriginJournal::add_chunk' in fn:
                return 'journal_append'
            if '::ValueOrigin::' in fn or any('::OriginJournal::'+name in fn for name in ('get', 'check_interaction')):
                return 'origin_summary'
            return 'inspection_wrapper'
    return 'standard_runtime'


def context_owner(frames):
    # the nearest semantic frame wins; outer record_origin cannot own a native callback
    for f in frames:
        domain = direct_domain(f)
        if domain is not None:
            return domain
        # out-of-line generic drop glue can carry the concrete journal type only in a caller
        if any(t in f['function'] for t in METADATA_TYPES):
            return 'inspector'
    return 'unknown'


def classify(frames, binary):
    if not frames:
        raise ValueError('empty sampled stack')
    physical = first_physical(frames)
    if physical[0]['module'] != binary:
        return {'bucket': 'unresolved_or_library', 'operation': 'unresolved_or_library',
                'owner': 'unknown', 'owner_evidence': 'library PC is kept outside inferred instruction costs'}
    if all(f['location'].startswith('??') for f in physical):
        return {'bucket': 'unresolved_executable', 'operation': 'unresolved_executable',
                'owner': 'unknown', 'owner_evidence': 'interrupted PC has no DWARF source'}
    operation = operation_of(physical)
    if operation in ('native_kernel', 'protocol_or_integration'):
        owner = 'native'
        evidence = 'native semantic frame in interrupted-PC inline chain'
    elif operation == 'inspection_integration':
        owner = 'inspection_integration'
        evidence = 'direct integration context frame in interrupted-PC inline chain'
    elif operation == 'rayon_runtime':
        owner = 'rayon'
        evidence = 'Rayon semantic frame in interrupted-PC inline chain'
    elif operation in ('journal_append', 'origin_summary', 'inspection_wrapper'):
        owner = 'inspector'
        evidence = 'inspector semantic frame in interrupted-PC inline chain'
    else:
        # concrete journal type arguments identify its synchronization even when inlining removes its caller
        typed_metadata = any(any(t in f['function'] for t in METADATA_TYPES) for f in physical)
        nearest_physical = context_owner(physical)
        if typed_metadata and nearest_physical not in ('native', 'rayon'):
            owner = 'inspector'
            evidence = 'concrete inspector metadata type in interrupted-PC inline chain'
        else:
            owner = context_owner(frames)
            evidence = 'nearest resolved semantic caller' if owner != 'unknown' else 'no resolved semantic caller'
    return {'bucket': owner + '.' + operation, 'operation': operation, 'owner': owner,
            'owner_evidence': evidence}


def inclusive_paths(frames):
    fns = [fn_base(f['function']) for f in frames]
    return {
        'record_origin': any('record_origin' in fn and 'fs_vuln_detection::' in fn for fn in fns),
        'pcs_open': any('two_adic_pcs::' in fn and ('open_internal' in fn or 'open_tracked' in fn) for fn in fns),
        'fri_prove': any(fn.startswith('p3_fri::prover::') for fn in fns),
        'fri_fold': any('two_adic_pcs::' in fn and ('fold_matrix' in fn or 'fold_pair_with_inspection' in fn) for fn in fns),
    }
