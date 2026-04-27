#include "clang/StaticAnalyzer/Core/Checker.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/CheckerContext.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/CallEvent.h"
#include "clang/StaticAnalyzer/Core/BugReporter/BugType.h"
#include "clang/StaticAnalyzer/Frontend/CheckerRegistry.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/ProgramStateTrait.h"
#include "clang/StaticAnalyzer/Core/PathSensitive/MemRegion.h"

using namespace clang;
using namespace clang::ento;

extern "C" const char clang_analyzerAPIVersionString[];

REGISTER_SET_WITH_PROGRAMSTATE(InitializedVaLists, const MemRegion *)

static bool isVPrintfFamily(const CallEvent &C)
{
    return C.isGlobalCFunction("vsnprintf") ||
           C.isGlobalCFunction("vfprintf") ||
           C.isGlobalCFunction("vprintf") ||
           C.isGlobalCFunction("vsprintf") ||
           C.isGlobalCFunction("vdprintf");
}

static bool isVaStart(const CallEvent &C)
{
    if (const IdentifierInfo *ID = C.getCalleeIdentifier())
        return ID->getName() == "__builtin_va_start" || ID->getName() == "va_start";
    return false;
}

class VaListUninitChecker : public Checker<check::PreCall, check::PostCall>
{
    mutable std::unique_ptr<BugType> BT;

public:
    void checkPostCall(const CallEvent &Call, CheckerContext &C) const
    {
        if (!isVaStart(Call) || Call.getNumArgs() == 0)
            return;

        if (auto L = Call.getArgSVal(0).getAs<loc::MemRegionVal>())
        {
            if (const MemRegion *Base = L->getRegion()->getBaseRegion())
            {
                ProgramStateRef St = C.getState()->add<InitializedVaLists>(Base);
                C.addTransition(St);
            }
        }
    }

    void checkPreCall(const CallEvent &Call, CheckerContext &C) const
    {
        if (!isVPrintfFamily(Call))
            return;

        unsigned ArgIdx = Call.getNumArgs() - 1;
        const MemRegion *Base =
            Call.getArgSVal(ArgIdx).getAsRegion();
        if (Base)
            Base = Base->getBaseRegion();

        if (!Base)
            return;

        ProgramStateRef St = C.getState();
        if (St->contains<InitializedVaLists>(Base))
            return;

        if (!BT)
            BT = std::make_unique<BugType>(
                this, "Uninitialized va_list", "API Misuse");

        ExplodedNode *N = C.generateNonFatalErrorNode();
        if (!N)
            return;

        auto R = std::make_unique<PathSensitiveBugReport>(
            *BT,
            "va_list is passed to v*printf-family function without a preceding "
            "va_start(); this is undefined behaviour and may crash.",
            N);
        R->addRange(Call.getArgExpr(ArgIdx)->getSourceRange());
        C.emitReport(std::move(R));
    }
};

extern "C" void registerVaListUninitChecker(CheckerRegistry &R)
{
    R.addChecker<VaListUninitChecker>(
        "fuzzer.VaListUninit",
        "Detect passing an uninitialized va_list to v*printf family",
        "");
}
