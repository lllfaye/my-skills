#!/usr/bin/env python3
"""Validate a bounded JSON dialogue graph and walk actual choice sequences."""
import argparse
import copy
import json
from collections import deque
from pathlib import Path

OPS = {'eq', 'ne', 'gt', 'gte', 'lt', 'lte'}


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON object key: ' + key)
        result[key] = value
    return result


def need(value, message):
    if not value:
        raise ValueError(message)


def typed(value, declaration):
    if declaration['type'] == 'bool':
        return type(value) is bool
    return type(value) is int and declaration['min'] <= value <= declaration['max']


def validate(data):
    need(isinstance(data, dict) and data.get('schema') == 'gameskill-dialogue-1', 'Unsupported schema')
    variables = data['variables']
    need(isinstance(variables, dict) and len(variables) <= 8, 'At most 8 variables supported')
    for name, dec in variables.items():
        need(type(name) is str and bool(name) and isinstance(dec, dict), 'Invalid variable declaration')
        need(dec.get('type') in ['int', 'bool'], 'Only int and bool variables supported')
        if dec['type'] == 'int':
            need(type(dec['min']) is int and type(dec['max']) is int,
                 'Integer bounds required')
            need(-1000 <= dec['min'] <= dec['max'] <= 1000 and dec['max'] - dec['min'] <= 20,
                 'Integer bounds must lie in [-1000,1000] with width <=20')
        need(typed(dec['initial'], dec), 'Initial value type or bounds invalid: ' + name)
    chars, locales = data['characters'], data['locales']
    need(isinstance(chars, dict) and bool(chars), 'characters must be a non-empty object')
    need(all(type(k) is str and k and type(v) is str and v for k, v in chars.items()), 'Invalid character')
    need(isinstance(locales, dict) and data['default_locale'] in locales, 'Missing default locale')
    for table in locales.values():
        need(isinstance(table, dict) and bool(table), 'Invalid locale table')
        need(all(type(k) is str and k and type(v) is str and v for k, v in table.items()), 'Empty text')
    nodes = data['nodes']
    need(isinstance(nodes, list) and 2 <= len(nodes) <= 64, 'Expected 2 to 64 nodes')
    ids = [node['id'] for node in nodes]
    need(all(type(x) is str and x for x in ids) and len(ids) == len(set(ids)), 'Node IDs invalid or repeated')
    need(data['start'] in ids, 'Missing start node')
    choice_ids, endings = set(), set()
    for node in nodes:
        need(node['speaker'] in chars, 'Unknown speaker')
        for table in locales.values():
            need(node['line'] in table, 'Missing line text: ' + node['line'])
        need('effects' not in node and 'next' not in node, 'Node effects/automatic jumps not supported')
        if 'ending' in node:
            need(type(node['ending']) is str and node['ending'] and node['ending'] not in endings,
                 'Ending IDs must be unique non-empty strings')
            need('choices' not in node, 'Ending cannot also have choices')
            endings.add(node['ending'])
            continue
        choices = node['choices']
        need(isinstance(choices, list) and 1 <= len(choices) <= 12, 'Expected 1 to 12 choices per non-ending')
        for choice in choices:
            cid = choice['id']
            need(type(cid) is str and cid and cid not in choice_ids, 'Choice IDs must be globally unique')
            choice_ids.add(cid)
            need(choice['to'] in ids, 'Unknown choice destination')
            for table in locales.values():
                need(choice['text'] in table, 'Missing choice text: ' + choice['text'])
            need(isinstance(choice['conditions'], list), 'conditions must be an AND-list')
            for cond in choice['conditions']:
                need(cond['var'] in variables and cond['op'] in OPS, 'Invalid condition variable/operator')
                dec = variables[cond['var']]
                if dec['type'] == 'bool':
                    need(cond['op'] in ['eq', 'ne'] and type(cond['value']) is bool, 'Boolean comparisons require eq/ne and boolean')
                else:
                    need(type(cond['value']) is int and -1000 <= cond['value'] <= 1000, 'Integer comparison value required')
            need(isinstance(choice['effects'], list), 'effects must be a list')
            for effect in choice['effects']:
                need(effect['var'] in variables and effect['op'] in ['set', 'add'], 'Invalid effect')
                dec = variables[effect['var']]
                if effect['op'] == 'set':
                    need(typed(effect['value'], dec), 'Invalid set value')
                else:
                    need(dec['type'] == 'int' and type(effect['value']) is int and -1000 <= effect['value'] <= 1000,
                         'Add supports integer deltas only')
    need(endings, 'At least one ending required')
    need(isinstance(data['scenarios'], dict) and bool(data['scenarios']), 'scenarios must be a non-empty object')
    for sequence in data['scenarios'].values():
        need(isinstance(sequence, list) and len(sequence) <= 1000, 'Scenario length exceeds 1000')
        need(all(type(cid) is str and cid in choice_ids for cid in sequence), 'Unknown scenario choice')
    return data


def initial(data):
    return {name: dec['initial'] for name, dec in data['variables'].items()}


def allowed(choice, state):
    for cond in choice['conditions']:
        a, b, op = state[cond['var']], cond['value'], cond['op']
        if not {'eq': lambda: a == b, 'ne': lambda: a != b,
                'gt': lambda: a > b, 'gte': lambda: a >= b,
                'lt': lambda: a < b, 'lte': lambda: a <= b}[op]():
            return False
    return True


def apply(choice, state, variables):
    result = dict(state)
    for effect in choice['effects']:
        name = effect['var']
        result[name] = effect['value'] if effect['op'] == 'set' else result[name] + effect['value']
        if not typed(result[name], variables[name]):
            raise ValueError('Effect out of domain: ' + name)
    return result


def walk(data, sequence):
    nodes = {n['id']: n for n in data['nodes']}
    current, state, trace = data['start'], initial(data), []
    for index, cid in enumerate(sequence):
        node = nodes[current]
        if 'ending' in node:
            return {'status': 'ended', 'ending': node['ending'], 'node': current,
                    'state': state, 'unused_choices': len(sequence) - index, 'trace': trace}
        choice = next((c for c in node['choices'] if c['id'] == cid), None)
        if choice is None or not allowed(choice, state):
            return {'status': 'blocked', 'blocked_choice': cid, 'node': current, 'state': state, 'trace': trace}
        before = dict(state)
        try:
            state = apply(choice, state, data['variables'])
        except ValueError as error:
            return {'status': 'effect_error', 'reason': str(error), 'node': current, 'state': before, 'trace': trace}
        trace.append({'node': current, 'choice': cid, 'to': choice['to'], 'before': before, 'after': dict(state)})
        current = choice['to']
    node = nodes[current]
    return {'status': 'ended' if 'ending' in node else 'incomplete',
            'ending': node.get('ending'), 'node': current, 'state': state,
            'unused_choices': 0, 'trace': trace}


def explore(data, limit=20000):
    nodes = {n['id']: n for n in data['nodes']}
    names = sorted(data['variables'])
    def key(node, state):
        return (node, tuple(state[n] for n in names))
    start = key(data['start'], initial(data))
    queue, visited, reverse = deque([start]), {start}, {start: set()}
    terminals, ending_paths, state_paths = set(), {}, {start: []}
    dead, errors, seen_choices = [], [], set()
    while queue:
        item = queue.popleft()
        node = nodes[item[0]]
        state = dict(zip(names, item[1]))
        if 'ending' in node:
            terminals.add(item)
            ending_paths.setdefault(node['ending'], state_paths[item])
            continue
        available = [c for c in node['choices'] if allowed(c, state)]
        if not available:
            dead.append({'node': item[0], 'state': state})
        for choice in available:
            seen_choices.add(choice['id'])
            try:
                changed = apply(choice, state, data['variables'])
            except ValueError as error:
                errors.append({'node': item[0], 'choice': choice['id'], 'state': state, 'error': str(error)})
                continue
            nxt = key(choice['to'], changed)
            if nxt not in visited:
                if len(visited) >= limit:
                    return {'status': 'search_limit', 'states_discovered': len(visited),
                            'reachable_endings_so_far': sorted(ending_paths),
                            'all_states_have_some_ending': None,
                            'warning': 'Partial traversal; no full coverage or absence-of-dead-ends conclusion.'}
                visited.add(nxt)
                state_paths[nxt] = state_paths[item] + [choice['id']]
                queue.append(nxt)
                reverse[nxt] = set()
            reverse[nxt].add(item)
    can_end, queue = set(terminals), deque(terminals)
    while queue:
        for prev in reverse[queue.popleft()]:
            if prev not in can_end:
                can_end.add(prev)
                queue.append(prev)
    defined_endings = {n['ending'] for n in nodes.values() if 'ending' in n}
    return {'status': 'complete', 'states_discovered': len(visited),
            'reachable_endings': sorted(ending_paths),
            'unreachable_endings': sorted(defined_endings - set(ending_paths)),
            'unreachable_nodes': sorted(set(nodes) - {k[0] for k in visited}),
            'choices_never_available': sorted({c['id'] for n in nodes.values() for c in n.get('choices', [])} - seen_choices),
            'dead_end_states': dead, 'effect_errors': errors,
            'all_states_have_some_ending': can_end == visited,
            'states_without_ending_count': len(visited - can_end),
            'states_without_ending_sample': [{'node': n, 'state': dict(zip(names, vals))} for n, vals in sorted(visited - can_end)[:20]],
            'ending_witnesses': ending_paths,
            'scope': 'Every reachable state has SOME ending path if true; intentional menu loops may still run forever.'}


def check(data, limit=20000):
    validate(data)
    need(type(limit) is int and 1 <= limit <= 20000, 'max-states must be integer 1..20000')
    return {'method': 'Bounded-state traversal and deterministic scenario walks; not engine or player playtests.',
            'graph': explore(data, limit),
            'scenarios': {name: walk(data, seq) for name, seq in data['scenarios'].items()}}


def self_test():
    d = {'schema': 'gameskill-dialogue-1', 'start': 's', 'default_locale': 'zh-CN',
         'characters': {'n': '旁白'}, 'variables': {'coins': {'type': 'int', 'min': 0, 'max': 3, 'initial': 2},
                                                 'bought': {'type': 'bool', 'initial': False}},
         'nodes': [{'id': 's', 'speaker': 'n', 'line': 's', 'choices': [
             {'id': 'buy', 'text': 'buy', 'to': 's',
              'conditions': [{'var': 'coins', 'op': 'gte', 'value': 2}, {'var': 'bought', 'op': 'eq', 'value': False}],
              'effects': [{'var': 'coins', 'op': 'add', 'value': -2}, {'var': 'bought', 'op': 'set', 'value': True}]},
             {'id': 'end', 'text': 'end', 'to': 'e', 'conditions': [], 'effects': []}]},
                   {'id': 'e', 'speaker': 'n', 'line': 'e', 'ending': 'done'}],
         'locales': {'zh-CN': {'s': '起点', 'buy': '购买', 'end': '离开', 'e': '结束'}},
         'scenarios': {'base': ['buy', 'end'], 'repeat': ['buy', 'buy']}}
    passed = []
    def test(name, value):
        if not value:
            raise AssertionError(name)
        passed.append(name)
    r = check(d)
    test('exact funds consumed once', r['scenarios']['base']['state'] == {'coins': 0, 'bought': True})
    test('repeat purchase blocked', r['scenarios']['repeat']['status'] == 'blocked' and r['scenarios']['repeat']['state']['coins'] == 0)
    test('ending reachable', r['graph']['reachable_endings'] == ['done'])
    test('every reachable state has exit', r['graph']['all_states_have_some_ending'])
    x = copy.deepcopy(d);x['variables']['coins']['initial'] = 1
    test('insufficient funds do not mutate state', check(x)['scenarios']['base']['state'] == {'coins': 1, 'bought': False})
    x = copy.deepcopy(d);x['nodes'][0]['choices'][0]['effects'].append({'var': 'coins', 'op': 'add', 'value': -1})
    y = check(x)
    test('multi-effect transaction rolls back', y['scenarios']['base']['status'] == 'effect_error' and y['scenarios']['base']['state'] == initial(x))
    test('reachable effect error reported', bool(y['graph']['effect_errors']))
    x = copy.deepcopy(d);x['nodes'][0]['choices'] = [x['nodes'][0]['choices'][0]];x['scenarios'] = {'base': ['buy']}
    test('all-hidden menu found', bool(check(x)['graph']['dead_end_states']))
    x = copy.deepcopy(d);x['nodes'][0]['choices'][0].update(conditions=[], effects=[]);x['nodes'][0]['choices'] = [x['nodes'][0]['choices'][0]];x['scenarios'] = {'base': ['buy']}
    y = check(x)['graph']
    test('closed loop has no ending path', not y['all_states_have_some_ending'] and y['states_without_ending_count'] == 1)
    test('unreachable ending found', y['unreachable_endings'] == ['done'])
    test('search cap is inconclusive', check(d, 1)['graph']['all_states_have_some_ending'] is None)
    test('terminal ignores trailing inputs', walk(d, ['end', 'buy'])['status'] == 'ended' and walk(d, ['end', 'buy'])['unused_choices'] == 1)
    x = copy.deepcopy(d)
    x['nodes'].append({'id': 't', 'speaker': 'n', 'line': 's', 'choices': [{'id': 'other', 'text': 'end', 'to': 'e', 'conditions': [], 'effects': []}]})
    x['nodes'][0]['choices'][0]['to'] = 't'
    test('choice not owned by current node blocked', check(x)['scenarios']['repeat']['status'] == 'blocked')
    x = copy.deepcopy(d);x['nodes'][0]['choices'][0].update(conditions=[], effects=[])
    test('intentional menu loop with exit accepted', check(x)['graph']['all_states_have_some_ending'])
    for name, mutate in [
        ('missing destination rejected', lambda x: x['nodes'][0]['choices'][0].update(to='missing')),
        ('missing text rejected', lambda x: x['locales']['zh-CN'].pop('buy')),
        ('duplicate node rejected', lambda x: x['nodes'].append(x['nodes'][0])),
        ('duplicate choice rejected', lambda x: x['nodes'][0]['choices'].append(x['nodes'][0]['choices'][0])),
        ('boolean as integer rejected', lambda x: x['variables']['coins'].update(initial=True)),
        ('undeclared variable rejected', lambda x: x['nodes'][0]['choices'][0]['conditions'][0].update(var='typo')),
        ('node entry effects rejected', lambda x: x['nodes'][0].update(effects=[])),
        ('wrong condition type rejected', lambda x: x['nodes'][0]['choices'][0]['conditions'][1].update(value=0)),
    ]:
        x = copy.deepcopy(d);mutate(x)
        try:
            check(x)
        except ValueError:
            passed.append(name)
        else:
            raise AssertionError(name)
    return {'tests_passed': len(passed), 'checks': passed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', nargs='?')
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--max-states', type=int, default=20000)
    parser.add_argument('--out')
    parser.add_argument('--overwrite', action='store_true')
    args = parser.parse_args()
    try:
        if args.self_test:
            result = self_test()
        elif args.input:
            result = check(json.loads(Path(args.input).read_text(encoding='utf-8'), object_pairs_hook=unique_object), args.max_states)
        else:
            parser.error('input or --self-test required')
        text = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
        if args.out:
            dest = Path(args.out)
            if args.input and (dest.resolve() == Path(args.input).resolve() or (dest.exists() and dest.samefile(Path(args.input)))):
                raise ValueError('Output path must differ from input path')
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open('w' if args.overwrite else 'x', encoding='utf-8') as stream:
                stream.write(text)
        else:
            print(text, end='')
    except (KeyError, ValueError, TypeError, OSError) as error:
        parser.exit(2, f'Error: {error}\n')


if __name__ == '__main__':
    main()
