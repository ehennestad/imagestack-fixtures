function filePath = path(fixture)
%path Full path of the file to open for a case.
%
%   filePath = stackfixtures.path(fixture) returns the path as a string.
%   fixture is one case from stackfixtures.list.
%
%   See also stackfixtures.list

    arguments
        fixture (1,1) struct
    end

    repositoryFolder = fileparts(fileparts(fileparts(mfilename('fullpath'))));
    filePath = string(fullfile(repositoryFolder, fixture.folder, fixture.open));
    if ~isfile(filePath)
        error('STACKFIXTURES:FileNotFound', 'The fixture file "%s" does not exist.', filePath)
    end
end
