#include <iostream>
#include <string>
#include <vector>
#include <unordered_map>
#include <unordered_set>
#include <functional>
#include <optional>

namespace zeus {
struct Atom { std::string predicate; std::vector<std::string> args; };
struct Rule { std::string name; std::vector<Atom> premises; Atom conclusion; };
using Substitution = std::unordered_map<std::string, std::string>;

std::string key(const Atom& a) {
    std::string r = a.predicate + "(";
    for (size_t i = 0; i < a.args.size(); ++i) r += (i ? "," : "") + a.args[i];
    return r + ")";
}
bool is_var(const std::string& t) { return !t.empty() && t[0] == '?'; }

bool unify_term(const std::string& p, const std::string& v, Substitution& b) {
    if (!is_var(p)) return p == v;
    auto it = b.find(p);
    if (it != b.end()) return it->second == v;
    b[p] = v;
    return true;
}
bool unify_atom(const Atom& p, const Atom& f, Substitution& b) {
    if (p.predicate != f.predicate || p.args.size() != f.args.size()) return false;
    for (size_t i = 0; i < p.args.size(); ++i)
        if (!unify_term(p.args[i], f.args[i], b)) return false;
    return true;
}

class KnowledgeBase {
public:
    std::vector<Atom> facts;
    std::unordered_set<std::string> known;
    bool add_fact(const Atom& f) {
        if (!known.insert(key(f)).second) return false;
        facts.push_back(f);
        return true;
    }
    bool contains(const Atom& f) const { return known.count(key(f)) > 0; }
};

std::optional<Atom> instantiate(const Atom& p, const Substitution& b) {
    Atom r = p;
    for (auto& arg : r.args) {
        if (!is_var(arg)) continue;
        auto it = b.find(arg);
        if (it == b.end()) return std::nullopt;
        arg = it->second;
    }
    return r;
}

class ZeusEngine {
    KnowledgeBase kb;
    std::vector<Rule> rules;
    size_t limit = 10000;
public:
    void add_fact(const Atom& f) { kb.add_fact(f); }
    void add_rule(const Rule& r) { rules.push_back(r); }
    void reason() {
        bool changed = true;
        size_t steps = 0;
        while (changed && steps < limit) {
            changed = false;
            const auto snapshot = kb.facts;
            for (const auto& rule : rules) {
                std::function<void(size_t, Substitution)> match = [&](size_t idx, Substitution b) {
                    if (steps >= limit) return;
                    if (idx == rule.premises.size()) {
                        if (auto res = instantiate(rule.conclusion, b); res && kb.add_fact(*res)) {
                            changed = true; ++steps;
                            std::cout << "[DERIVED] " << rule.name << " -> " << key(*res) << "\n";
                        }
                        return;
                    }
                    for (const auto& fact : snapshot) {
                        Substitution next = b;
                        if (unify_atom(rule.premises[idx], fact, next)) match(idx + 1, next);
                    }
                };
                match(0, {});
            }
        }
        std::cout << "[STABLE] Fixed point reached (" << steps << " derivations).\n";
    }
    bool knows(const Atom& f) const { return kb.contains(f); }
};
} // namespace zeus

int main(int argc, char** argv) {
    using namespace zeus;
    ZeusEngine z;
    // Crypto Arbitrage & Risk Verification Rules
    z.add_rule({"SPREAD_VALID", {{"positive_spread", {"?pair"}}, {"low_slippage", {"?pair"}}}, {"candidate_trade", {"?pair"}}});
    z.add_rule({"RISK_CLEARED", {{"candidate_trade", {"?pair"}}, {"evt_safe", {"?pair"}}, {"gasless_route", {"?pair"}}}, {"authorize_execution", {"?pair"}}});

    std::string pair = (argc > 1) ? argv[1] : "ETH_USD";
    z.add_fact({"positive_spread", {pair}});
    z.add_fact({"low_slippage", {pair}});
    z.add_fact({"evt_safe", {pair}});
    z.add_fact({"gasless_route", {pair}});

    z.reason();
    std::cout << "ZEUS_DECISION(" << pair << "): " << (z.knows({"authorize_execution", {pair}}) ? "AUTHORIZED" : "REJECTED") << "\n";
    return 0;
}
