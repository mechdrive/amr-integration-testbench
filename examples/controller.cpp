// C++17 scan controller. One row of 11 unsigned registers per stdin line.
#include <array>
#include <iostream>
#include <sstream>
#include <string>

enum Command { Wait, Request, Start, Deliver, Recover, Cancel };

int main() {
    Command phase = Wait;
    for (int index = 0; index <= 10; ++index) {
        std::string line;
        if (!std::getline(std::cin, line)) return 2;
        std::istringstream input(line);
        std::array<int, 11> words{};
        for (int& value : words)
            if (!(input >> value) || value < 0 || value > 65535) return 2;
        if (words[0] != index) return 2;
        Command cmd = Wait;
        if (phase < Deliver) {
            if (index >= 8) cmd = Recover;
            else if (words[7]) {
                if (words[9]) cmd = Cancel;
                else if (words[8] || (phase != Wait && !words[2])) cmd = Recover;
                else if (phase == Wait && words[2] && words[3]) cmd = words[5] ? Recover : Request;
                else if (phase == Request && words[4] == words[1]) cmd = Start;
                else if (phase == Start && words[5] && words[6] == words[1]) cmd = Deliver;
            }
        }
        if (cmd != Wait) phase = cmd;
        std::cout << cmd << std::endl;
    }
    return 0;
}
