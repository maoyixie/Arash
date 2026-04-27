#include <optional>
#include "clang/StaticAnalyzer/Core/Checker.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/CheckerContext.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/CallEvent.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/SymbolManager.h"
#include "clang/StaticAnalyzer/Core/BugReporter/BugType.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/ProgramStateTrait.h"
#include "clang/StaticAnalyzer/Frontend/CheckerRegistry.h"

using namespace clang;
using namespace ento;

REGISTER_SET_WITH_PROGRAMSTATE(HeapAllocs, const MemRegion *)

namespace
{

    class FreeMisuseChecker
        : public Checker<check::PreCall, check::PostCall, check::DeadSymbols>
    {

        mutable std::unique_ptr<BugType> BTNeverMalloc;
        mutable std::unique_ptr<BugType> BTOffsetFree;

        static bool isAllocLike(StringRef N)
        {
            return N == "malloc" || N == "calloc" || N == "realloc" ||
                   N == "strdup" || N == "strndup" || N == "aligned_alloc";
        }

    public:
        void checkPostCall(const CallEvent &Call, CheckerContext &C) const
        {
            const IdentifierInfo *ID = Call.getCalleeIdentifier();
            if (!ID || !isAllocLike(ID->getName()))
                return;

            if (const MemRegion *R = Call.getReturnValue().getAsRegion())
            {
                const MemRegion *Base = R->getBaseRegion();
                if (isa<HeapSpaceRegion>(Base))
                {
                    C.addTransition(C.getState()->add<HeapAllocs>(Base));
                }
            }
        }

        void checkPreCall(const CallEvent &Call, CheckerContext &C) const
        {
            if (!Call.isGlobalCFunction("free"))
                return;

            const Expr *ArgE = Call.getArgExpr(0);
            const MemRegion *R = Call.getArgSVal(0).getAsRegion();
            if (!R)
                return;

            const MemRegion *Base = R->getBaseRegion();
            ProgramStateRef St = C.getState();

            bool InHeap = isa<HeapSpaceRegion>(R->getMemorySpace());
            bool Seen = St->contains<HeapAllocs>(Base);

            if (!InHeap || !Seen)
            {
                if (!BTNeverMalloc)
                    BTNeverMalloc = std::make_unique<BugType>(
                        this, "free() on non‑malloc pointer", "Memory Error");

                reportBug(C, *BTNeverMalloc, ArgE,
                          "Pointer passed to free() was not returned by a malloc‑family "
                          "function.");
                return;
            }

            if (R != Base)
            {
                if (!BTOffsetFree)
                    BTOffsetFree = std::make_unique<BugType>(
                        this, "free() on heap‑internal pointer", "Memory Error");

                reportBug(C, *BTOffsetFree, ArgE,
                          "Pointer passed to free() is an interior address inside the "
                          "allocated block. Only the original base pointer may be freed.");
                return;
            }

            C.addTransition(St->remove<HeapAllocs>(Base));
        }

        void checkDeadSymbols(SymbolReaper &, CheckerContext &) const {}

    private:
        void reportBug(CheckerContext &C,
                       BugType &BT,
                       const Expr *E,
                       StringRef Msg) const
        {
            if (ExplodedNode *N = C.generateNonFatalErrorNode())
            {
                auto R = std::make_unique<PathSensitiveBugReport>(BT, Msg, N);
                R->addRange(E->getSourceRange());
                C.emitReport(std::move(R));
            }
        }
    };

}

extern "C" void registerFreeMisuseChecker(CheckerRegistry &registry)
{
    registry.addChecker<FreeMisuseChecker>(
        "fuzzer.FreeMisuse",
        "Detect non‑malloc or heap‑internal pointer passed to free()",
        "");
}
